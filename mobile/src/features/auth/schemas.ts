import { z } from 'zod';

export const loginSchema = z.object({
  identifier: z.string().trim().min(3, 'Enter your email or phone number'),
  password: z.string().min(1, 'Enter your password'),
});

export type LoginFormValues = z.infer<typeof loginSchema>;

export const registerSchema = z
  .object({
    role: z.enum(['CUSTOMER', 'PARTNER_PHARMACY', 'DELIVERY_PARTNER']),
    full_name: z.string().trim().min(2, 'Enter your full name'),
    email: z.string().trim().email('Enter a valid email address'),
    phone: z
      .string()
      .trim()
      .regex(/^\+?[1-9]\d{7,14}$/, 'Use valid format e.g. +919876543210'),
    password: z
      .string()
      .min(8, 'Minimum 8 characters')
      .regex(/[A-Za-z]/, 'Must contain at least one letter')
      .regex(/\d/, 'Must contain at least one digit'),
    // Optional role fields validated conditionally via superRefine
    pharmacy_name: z.string().optional(),
    legal_entity_name: z.string().optional(),
    drug_license_number: z.string().optional(),
    gst_number: z.string().optional(),
    address_line1: z.string().optional(),
    city: z.string().optional(),
    state: z.string().optional(),
    postal_code: z.string().optional(),
    latitude: z.string().optional(),
    longitude: z.string().optional(),
    vehicle_type: z.enum(['BIKE', 'SCOOTER', 'EV', 'CAR']).optional(),
    vehicle_registration: z.string().optional(),
    driving_license_number: z.string().optional(),
  })
  .superRefine((data, ctx) => {
    if (data.role === 'PARTNER_PHARMACY') {
      const reqFields: (keyof typeof data)[] = [
        'pharmacy_name',
        'legal_entity_name',
        'drug_license_number',
        'address_line1',
        'city',
        'state',
        'postal_code',
      ];
      for (const f of reqFields) {
        if (!data[f] || String(data[f]).trim().length < 2) {
          ctx.addIssue({
            code: z.ZodIssueCode.custom,
            path: [f],
            message: 'Required for partner pharmacy verification',
          });
        }
      }
      if (
        data.latitude?.trim() &&
        (!/^-?\d+(?:\.\d+)?$/.test(data.latitude.trim()) ||
          Number(data.latitude.trim()) < -90 ||
          Number(data.latitude.trim()) > 90)
      ) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ['latitude'],
          message: 'Latitude must be between -90 and 90',
        });
      }
      if (
        data.longitude?.trim() &&
        (!/^-?\d+(?:\.\d+)?$/.test(data.longitude.trim()) ||
          Number(data.longitude.trim()) < -180 ||
          Number(data.longitude.trim()) > 180)
      ) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ['longitude'],
          message: 'Longitude must be between -180 and 180',
        });
      }
    }
    if (data.role === 'DELIVERY_PARTNER') {
      if (!data.vehicle_registration || data.vehicle_registration.trim().length < 4) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ['vehicle_registration'],
          message: 'Enter vehicle registration number',
        });
      }
      if (!data.driving_license_number || data.driving_license_number.trim().length < 5) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ['driving_license_number'],
          message: 'Enter driving license number',
        });
      }
    }
  });

export type RegisterFormValues = z.infer<typeof registerSchema>;

export const addressSchema = z.object({
  label: z.string().trim().min(1, 'Label is required (e.g. Home, Work)'),
  recipient_name: z.string().trim().min(2, 'Recipient name required'),
  recipient_phone: z
    .string()
    .trim()
    .regex(/^\+?[1-9]\d{7,14}$/, 'Enter valid phone e.g. +919876543210'),
  address_line1: z.string().trim().min(4, 'Street / flat address required'),
  address_line2: z.string().optional(),
  landmark: z.string().optional(),
  city: z.string().trim().min(2, 'City required'),
  state: z.string().trim().min(2, 'State required'),
  postal_code: z.string().trim().min(4, 'Postal code required'),
  is_default: z.boolean().optional(),
});

export type AddressFormValues = z.infer<typeof addressSchema>;
