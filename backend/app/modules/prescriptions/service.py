"""Service layer for prescription upload, AI extraction, matching, and pharmacist review."""

import asyncio
from decimal import Decimal
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_log
from app.core.database import utc_now
from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from app.core.permissions import CurrentPrincipal, RoleCode
from app.core.storage import PrivateFileStorage
from app.modules.auth.models import PharmacistProfile, User
from app.modules.customers.models import CustomerProfile
from app.modules.deliveries.ws import ws_hub
from app.modules.notifications.service import NotificationService
from app.modules.orders.state_machine import OrderStatus, assert_order_transition
from app.modules.prescriptions.extractor import ExtractionRunResult, PrescriptionExtractor
from app.modules.prescriptions.matcher import PrescriptionCatalogueMatcher
from app.modules.prescriptions.models import (
    Prescription,
    PrescriptionExtraction,
    PrescriptionItem,
    PrescriptionReview,
)
from app.modules.prescriptions.repository import PrescriptionRepository
from app.modules.prescriptions.schemas import (
    MatchedMedicineSummary,
    PrescriptionExtractionOut,
    PrescriptionItemOut,
    PrescriptionOut,
    PrescriptionReviewOut,
    PrescriptionReviewRequest,
)
from app.modules.prescriptions.state_machine import (
    PrescriptionStatus,
    assert_prescription_transition,
    validate_rx_item_coverage,
)


class PrescriptionService:
    def __init__(
        self,
        db: AsyncSession,
        *,
        storage: PrivateFileStorage | None = None,
        extractor: PrescriptionExtractor | None = None,
    ) -> None:
        self.db = db
        self.repo = PrescriptionRepository(db)
        self.storage = storage or PrivateFileStorage()
        self.extractor = extractor or PrescriptionExtractor()
        self.matcher = PrescriptionCatalogueMatcher(db)

    async def _require_customer_profile(self, user_id: uuid.UUID) -> CustomerProfile:
        profile = await self.repo.get_customer_profile(user_id)
        if profile is None:
            profile = CustomerProfile(user_id=user_id)
            self.db.add(profile)
            await self.db.flush()
        return profile

    async def _to_out(self, rx: Prescription) -> PrescriptionOut:
        latest_ext = rx.extractions[0] if rx.extractions else None
        latest_items = (
            [i for i in rx.items if i.extraction_id == latest_ext.id]
            if latest_ext is not None
            else list(rx.items)
        )
        med_ids = [
            m_id
            for item in latest_items
            for m_id in (item.matched_medicine_id, item.pharmacist_medicine_id)
            if m_id is not None
        ]
        med_map = await self.repo.get_medicines_by_ids(med_ids)

        item_outs: list[PrescriptionItemOut] = []
        unmatched = 0
        for item in latest_items:
            effective_med_id = item.pharmacist_medicine_id or item.matched_medicine_id
            med_obj = med_map.get(effective_med_id) if effective_med_id else None
            if effective_med_id is None:
                unmatched += 1
            item_outs.append(
                PrescriptionItemOut(
                    id=item.id,
                    raw_line=item.raw_line,
                    extracted_medicine_name=item.extracted_medicine_name,
                    extracted_strength=item.extracted_strength,
                    extracted_dosage_form=item.extracted_dosage_form,
                    dosage=item.dosage,
                    frequency=item.frequency,
                    duration=item.duration,
                    quantity=item.quantity,
                    confidence=item.confidence,
                    matched_medicine_id=item.matched_medicine_id,
                    match_score=item.match_score,
                    matched_medicine=(
                        MatchedMedicineSummary(
                            id=med_obj.id,
                            brand_name=med_obj.brand_name,
                            generic_name=med_obj.generic_name,
                            strength=med_obj.strength,
                            dosage_form=med_obj.dosage_form,
                            selling_price=med_obj.selling_price,
                            rx_required=med_obj.rx_required,
                        )
                        if med_obj is not None
                        else None
                    ),
                    pharmacist_medicine_id=item.pharmacist_medicine_id,
                    pharmacist_corrected_name=item.pharmacist_corrected_name,
                    pharmacist_corrected_strength=item.pharmacist_corrected_strength,
                    pharmacist_corrected_quantity=item.pharmacist_corrected_quantity,
                    is_confirmed_by_pharmacist=item.is_confirmed_by_pharmacist,
                )
            )

        ext_out = (
            PrescriptionExtractionOut(
                id=latest_ext.id,
                engine=latest_ext.engine,
                model_name=latest_ext.model_name,
                doctor_name=latest_ext.doctor_name,
                doctor_registration_no=latest_ext.doctor_registration_no,
                clinic_name=latest_ext.clinic_name,
                patient_name=latest_ext.patient_name,
                prescribed_date=latest_ext.prescribed_date,
                overall_confidence=latest_ext.overall_confidence,
                warnings=list(latest_ext.warnings_json or []),
                created_at=latest_ext.created_at,
            )
            if latest_ext is not None
            else None
        )

        replaced_by = (
            await self.db.execute(
                select(Prescription.id)
                .where(Prescription.replaced_from_prescription_id == rx.id)
                .limit(1)
            )
        ).scalar_one_or_none()

        pharm_map: dict[uuid.UUID, tuple[str | None, str]] = {}
        if rx.reviews:
            p_ids = list({r.pharmacist_id for r in rx.reviews})
            rows = (
                await self.db.execute(
                    select(PharmacistProfile.id, User.full_name, PharmacistProfile.registration_number)
                    .join(User, PharmacistProfile.user_id == User.id)
                    .where(PharmacistProfile.id.in_(p_ids))
                )
            ).all()
            pharm_map = {pid: (fname, reg) for pid, fname, reg in rows}

        review_outs = [
            PrescriptionReviewOut(
                id=r.id,
                pharmacist_id=r.pharmacist_id,
                pharmacist_name=pharm_map.get(r.pharmacist_id, (None, None))[0],
                pharmacist_registration_number=pharm_map.get(r.pharmacist_id, (None, None))[1],
                decision=r.decision,
                remarks=r.remarks,
                reviewed_at=r.reviewed_at,
            )
            for r in rx.reviews
        ]

        return PrescriptionOut(
            id=rx.id,
            customer_id=rx.customer_id,
            original_filename=rx.original_filename,
            mime_type=rx.mime_type,
            file_size_bytes=rx.file_size_bytes,
            status=rx.status,
            replaced_from_prescription_id=rx.replaced_from_prescription_id,
            replaced_by_prescription_id=replaced_by,
            customer_notes=rx.customer_notes,
            latest_extraction=ext_out,
            items=item_outs,
            unmatched_count=unmatched,
            reviews=review_outs,
            created_at=rx.created_at,
            updated_at=rx.updated_at,
        )

    async def _persist_extraction_and_match(
        self,
        *,
        rx: Prescription,
        run: ExtractionRunResult,
    ) -> None:
        assert_prescription_transition(rx.status, PrescriptionStatus.PROCESSING)
        rx.status = PrescriptionStatus.PROCESSING.value
        await self.db.flush()

        parsed = run.parsed

        ext = PrescriptionExtraction(
            prescription_id=rx.id,
            engine=run.engine,
            model_name=run.model_name,
            doctor_name=parsed.doctor_name,
            doctor_registration_no=parsed.doctor_registration_no,
            clinic_name=parsed.clinic_name,
            patient_name=parsed.patient_name,
            prescribed_date=parsed.prescribed_date,
            overall_confidence=(
                Decimal(str(round(parsed.overall_confidence, 3)))
                if parsed.overall_confidence is not None
                else None
            ),
            warnings_json=list(parsed.warnings),
            raw_response_json=run.raw_payload,
        )
        self.db.add(ext)
        await self.db.flush()

        catalogue = await self.matcher.load_active_catalogue()
        for item in parsed.items:
            match = self.matcher.match_item(
                catalogue=catalogue,
                extracted_name=item.medicine_name,
                extracted_strength=item.strength,
                extracted_form=item.dosage_form,
            )
            self.db.add(
                PrescriptionItem(
                    extraction_id=ext.id,
                    prescription_id=rx.id,
                    raw_line=item.raw_line,
                    extracted_medicine_name=item.medicine_name,
                    extracted_strength=item.strength,
                    extracted_dosage_form=item.dosage_form,
                    dosage=item.dosage,
                    frequency=item.frequency,
                    duration=item.duration,
                    quantity=item.quantity,
                    confidence=(
                        Decimal(str(round(item.confidence, 3)))
                        if item.confidence is not None
                        else None
                    ),
                    matched_medicine_id=match.medicine_id,
                    match_score=match.score,
                )
            )

        assert_prescription_transition(rx.status, PrescriptionStatus.EXTRACTED)
        rx.status = PrescriptionStatus.EXTRACTED.value
        await self.db.flush()

        assert_prescription_transition(rx.status, PrescriptionStatus.NEEDS_REVIEW)
        rx.status = PrescriptionStatus.NEEDS_REVIEW.value
        await self.db.flush()

    async def upload_prescription(
        self,
        principal: CurrentPrincipal,
        *,
        file_bytes: bytes,
        original_filename: str,
        declared_mime: str | None,
        customer_notes: str | None = None,
        replaced_from_id: uuid.UUID | None = None,
    ) -> PrescriptionOut:
        profile = await self._require_customer_profile(principal.user_id)

        old_rx: Prescription | None = None
        if replaced_from_id is not None:
            old_rx = await self.repo.get_prescription(replaced_from_id)
            if old_rx is None:
                raise NotFoundError("Original prescription not found.")
            if old_rx.customer_id != profile.id:
                raise AuthorizationError(
                    "You are not authorized to replace this prescription."
                )
            already_replaced = (
                await self.db.execute(
                    select(Prescription.id)
                    .where(Prescription.replaced_from_prescription_id == old_rx.id)
                    .limit(1)
                )
            ).scalar_one_or_none()
            if already_replaced is not None:
                raise ConflictError(
                    "A replacement has already been uploaded for this prescription."
                )
            # Enforce state machine transition on original Rx before replacing
            assert_prescription_transition(old_rx.status, PrescriptionStatus.UPLOADED)

        stored = self.storage.save_prescription_bytes(
            data=file_bytes,
            declared_mime=declared_mime,
        )

        # Offload blocking Gemini / Tesseract extraction to a worker thread outside any DB lock
        try:
            run = await asyncio.to_thread(
                self.extractor.extract,
                file_bytes=file_bytes,
                mime_type=stored.mime_type,
            )

            rx = Prescription(
                customer_id=profile.id,
                file_storage_key=stored.storage_key,
                original_filename=(original_filename or "prescription")[:255],
                mime_type=stored.mime_type,
                file_size_bytes=stored.size_bytes,
                sha256_hash=stored.sha256_hash,
                status=PrescriptionStatus.UPLOADED.value,
                replaced_from_prescription_id=old_rx.id if old_rx else None,
                customer_notes=customer_notes.strip() if customer_notes else None,
            )
            self.db.add(rx)
            await self.db.flush()

            await self._persist_extraction_and_match(rx=rx, run=run)

            if old_rx is not None:
                await self.repo.repoint_awaiting_orders(
                    old_rx_id=old_rx.id, new_rx_id=rx.id
                )

            await NotificationService(self.db).notify_admins_in_tx(
                title="Prescription Awaiting Review",
                body=f"{original_filename or 'Prescription'} uploaded ({len(run.parsed.items)} item(s) detected).",
                category="PRESCRIPTION",
                reference_type="prescription",
                reference_id=rx.id,
            )

            await record_audit_log(
                self.db,
                actor_user_id=principal.user_id,
                actor_role=principal.active_role.value,
                action="PRESCRIPTION_REPLACED" if old_rx else "PRESCRIPTION_UPLOADED",
                resource_type="prescription",
                resource_id=str(rx.id),
                after_state={
                    "status": rx.status,
                    "replaced_from": str(old_rx.id) if old_rx else None,
                },
            )
            await self.db.commit()
        except Exception:
            self.storage.delete_key(stored.storage_key)
            raise

        await ws_hub.broadcast(
            "admin:ops",
            "PRESCRIPTION_UPLOADED",
            {"prescription_id": str(rx.id), "status": rx.status},
        )
        loaded = await self.repo.get_prescription(rx.id)
        return await self._to_out(loaded or rx)

    async def list_mine(self, principal: CurrentPrincipal) -> list[PrescriptionOut]:
        profile = await self._require_customer_profile(principal.user_id)
        rows = await self.repo.list_customer_prescriptions(profile.id)
        return [await self._to_out(r) for r in rows]

    async def get_detail(
        self, principal: CurrentPrincipal, rx_id: uuid.UUID
    ) -> PrescriptionOut:
        rx = await self.repo.get_prescription(rx_id)
        if rx is None:
            raise NotFoundError("Prescription not found.")
        if RoleCode.ADMIN_PHARMACIST not in principal.roles:
            profile = await self._require_customer_profile(principal.user_id)
            if rx.customer_id != profile.id:
                raise AuthorizationError(
                    "You are not authorized to access this prescription."
                )
        return await self._to_out(rx)

    async def get_private_file(
        self, principal: CurrentPrincipal, rx_id: uuid.UUID
    ) -> tuple[bytes, str, str]:
        rx = await self.repo.get_prescription(rx_id)
        if rx is None:
            raise NotFoundError("Prescription not found.")
        if RoleCode.ADMIN_PHARMACIST not in principal.roles:
            profile = await self._require_customer_profile(principal.user_id)
            if rx.customer_id != profile.id:
                raise AuthorizationError(
                    "You are not authorized to download this prescription file."
                )
        content = self.storage.read_bytes(rx.file_storage_key)
        return content, rx.mime_type, rx.original_filename

    async def get_private_preview(
        self,
        principal: CurrentPrincipal,
        rx_id: uuid.UUID,
        *,
        page: int = 1,
    ) -> tuple[bytes, int]:
        rx = await self.repo.get_prescription(rx_id)
        if rx is None:
            raise NotFoundError("Prescription not found.")
        if RoleCode.ADMIN_PHARMACIST not in principal.roles:
            profile = await self._require_customer_profile(principal.user_id)
            if rx.customer_id != profile.id:
                raise AuthorizationError(
                    "You are not authorized to preview this prescription file."
                )
        return await asyncio.to_thread(
            self.storage.render_prescription_preview_png,
            rx.file_storage_key,
            rx.mime_type,
            page=page,
        )

    async def list_review_queue(
        self, *, status: str | None = None, limit: int = 100
    ) -> list[PrescriptionOut]:
        rows = await self.repo.list_review_queue(status=status)
        return [await self._to_out(r) for r in rows[:limit]]

    async def review_prescription(
        self,
        admin: CurrentPrincipal,
        rx_id: uuid.UUID,
        payload: PrescriptionReviewRequest,
    ) -> PrescriptionOut:
        pharmacist = await self.repo.get_pharmacist_profile(admin.user_id)
        if pharmacist is None or not pharmacist.is_authorized_reviewer:
            raise AuthorizationError(
                "Only an authorized pharmacist profile can review prescriptions."
            )

        rx = await self.repo.get_prescription(rx_id)
        if rx is None:
            raise NotFoundError("Prescription not found.")

        target = PrescriptionStatus(payload.decision)
        before = {"status": rx.status}
        assert_prescription_transition(rx.status, target)

        items_by_id = {i.id: i for i in rx.items}
        for corr in payload.item_corrections:
            target_item = items_by_id.get(corr.item_id)
            if target_item is None:
                raise NotFoundError(f"Prescription item {corr.item_id} not found.")
            if corr.pharmacist_medicine_id is not None:
                med_map = await self.repo.get_medicines_by_ids(
                    [corr.pharmacist_medicine_id]
                )
                if corr.pharmacist_medicine_id not in med_map:
                    raise NotFoundError("Selected catalogue medicine not found.")
                target_item.pharmacist_medicine_id = corr.pharmacist_medicine_id
            if corr.pharmacist_corrected_name is not None:
                target_item.pharmacist_corrected_name = (
                    corr.pharmacist_corrected_name.strip()
                )
            if corr.pharmacist_corrected_strength is not None:
                target_item.pharmacist_corrected_strength = (
                    corr.pharmacist_corrected_strength.strip()
                )
            if corr.pharmacist_corrected_quantity is not None:
                target_item.pharmacist_corrected_quantity = (
                    corr.pharmacist_corrected_quantity
                )
            target_item.is_confirmed_by_pharmacist = corr.is_confirmed_by_pharmacist

        rx.status = target.value
        review = PrescriptionReview(
            prescription_id=rx.id,
            pharmacist_id=pharmacist.id,
            decision=target.value,
            remarks=payload.remarks.strip(),
            reviewed_at=utc_now(),
        )
        self.db.add(review)

        # Synchronize linked orders waiting for pharmacist clinical sign-off
        from app.modules.customers.models import CustomerProfile
        from app.modules.notifications.service import NotificationService
        from app.modules.payments.service import PaymentService

        if target in {PrescriptionStatus.APPROVED, PrescriptionStatus.REJECTED}:
            linked_orders = await self.repo.list_linked_awaiting_orders(rx.id)
            order_target = (
                OrderStatus.APPROVED
                if target == PrescriptionStatus.APPROVED
                else OrderStatus.REJECTED
            )
            for order in linked_orders:
                if order_target == OrderStatus.APPROVED and order.requires_prescription:
                    req_items = [
                        (i.medicine_id, i.quantity)
                        for i in order.items
                        if i.rx_required_snapshot
                    ]
                    validate_rx_item_coverage(rx, req_items)
                assert_order_transition(order.status, order_target)
                order.status = order_target.value
                if order_target == OrderStatus.REJECTED:
                    order.cancellation_reason = f"Prescription rejected: {payload.remarks.strip()}"
                    if order.payment_status == "CAPTURED":
                        await PaymentService(self.db).initiate_refund_in_tx(
                            order=order,
                            actor_user_id=admin.user_id,
                            reason=order.cancellation_reason,
                        )
                        assert_order_transition(order.status, OrderStatus.REFUND_PENDING)
                        order.status = OrderStatus.REFUND_PENDING.value

        cust_uid = await self.db.scalar(
            select(CustomerProfile.user_id).where(CustomerProfile.id == rx.customer_id)
        )
        if cust_uid is not None:
            await NotificationService(self.db).create_in_tx(
                user_id=cust_uid,
                title=f"Prescription {target.value.replace('_', ' ').title()}",
                body=f"Pharmacist updated your prescription status to {target.value}.",
                category="PRESCRIPTION",
                reference_type="prescription",
                reference_id=rx.id,
            )

        await record_audit_log(
            self.db,
            actor_user_id=admin.user_id,
            actor_role=admin.active_role.value,
            action=f"PRESCRIPTION_{target.value}",
            resource_type="prescription",
            resource_id=str(rx.id),
            before_state=before,
            after_state={
                "status": rx.status,
                "remarks": payload.remarks.strip(),
                "pharmacist_id": str(pharmacist.id),
            },
        )
        await self.db.commit()
        loaded = await self.repo.get_prescription(rx.id)
        return await self._to_out(loaded or rx)
