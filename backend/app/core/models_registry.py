"""Central SQLAlchemy model registry ensuring all tables are loaded into Base.metadata."""

from app.core.audit import ApplicationSetting, AuditLog  # noqa: F401
from app.modules.auth.models import (  # noqa: F401
    AuthSession,
    PasswordResetToken,
    PharmacistProfile,
    Role,
    User,
    UserRole,
)
from app.modules.customers.models import CustomerAddress, CustomerProfile  # noqa: F401
from app.modules.deliveries.models import (  # noqa: F401
    Delivery,
    DeliveryAssignment,
    DeliveryEvent,
    DeliveryLocation,
    DeliveryPartner,
    ProofOfDelivery,
)
from app.modules.fulfilment.models import Fulfilment, FulfilmentItem  # noqa: F401
from app.modules.inventory.models import (  # noqa: F401
    HubInventory,
    InventoryLocation,
    InventoryMovement,
    InventoryReservation,
    MedicineBatch,
)
from app.modules.medicines.models import (  # noqa: F401
    Category,
    Medicine,
    MedicineImage,
    MedicineIngredient,
)
from app.modules.notifications.models import Notification  # noqa: F401
from app.modules.orders.models import Cart, CartItem, Order, OrderItem  # noqa: F401
from app.modules.partners.inventory_models import PartnerInventory  # noqa: F401
from app.modules.partners.models import PartnerPharmacy  # noqa: F401
from app.modules.payments.models import (  # noqa: F401
    PartnerSettlement,
    Payment,
    PaymentTransaction,
    Refund,
)
from app.modules.procurement.models import (  # noqa: F401
    ProcurementEvent,
    ProcurementItem,
    ProcurementRequest,
)
from app.modules.prescriptions.models import (  # noqa: F401
    Prescription,
    PrescriptionExtraction,
    PrescriptionItem,
    PrescriptionReview,
)
