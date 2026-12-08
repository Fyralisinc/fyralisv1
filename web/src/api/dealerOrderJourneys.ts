import { z } from "zod";

const label = z.string().min(1);
const amount = z.string().regex(/^\d+(?:\.\d+)?$/);
const record = z.object({ subscription_id: label, case_id: label });

export const dealerOrderJourneySchema = z.object({
  dealer: label,
  origin_invoice_number: label,
  origin_invoice_balance: amount.nullable(),
  origin_invoice_net_posted: z
    .string()
    .regex(/^-?\d+(?:\.\d+)?$/)
    .nullable(),
  disputed_balance: amount.nullable(),
  undisputed_balance: amount.nullable(),
  order_number: label,
  order_line: label,
  status: z.enum([
    "on_hold",
    "ready_for_finance",
    "evidence_requested",
    "released",
    "delivery_signed",
    "invoiced",
    "collected",
    "cancelled",
  ]),
  hold_reason: label,
  owner_label: label,
  due_date: z.iso.date().nullable(),
  next_action: label,
  signed_delivery_reference: label.nullable(),
  issued_invoice_number: label.nullable(),
  issued_invoice_amount: amount.nullish(),
  issued_invoice_balance: amount.nullable(),
  currency: z.literal("NPR"),
  evidence_ids: z.array(label),
  origin_invoice_record: record.nullish(),
  order_record: record.nullish(),
  issued_invoice_record: record.nullish(),
});

export type DealerOrderJourney = z.infer<typeof dealerOrderJourneySchema>;
