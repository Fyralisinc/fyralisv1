import type { DealerOrderJourney } from "../api/dealerOrderJourneys";
import { workspaceHref, type WorkspaceLocation } from "../state/ui";
import { formatAmount } from "./morningBriefFacts";
import { ProductIcon } from "./ProductIcon";
import { FollowUpDate } from "./RecordFollowUpDetail";
import "../design/linked-dealer-order.css";

const stageLabels: Record<DealerOrderJourney["status"], string> = {
  on_hold: "On credit hold",
  ready_for_finance: "Ready for Finance review",
  evidence_requested: "Waiting for more evidence",
  released: "Released for fulfilment",
  delivery_signed: "Delivery signed",
  invoiced: "Invoiced",
  collected: "Paid",
  cancelled: "Order cancelled",
};

export function dealerOrderKey(journey: DealerOrderJourney) {
  return JSON.stringify([
    journey.dealer,
    journey.origin_invoice_number,
    journey.order_number,
    journey.order_line,
  ]);
}

export function LinkedDealerOrder({
  journey,
  showOriginalInvoice,
  onNavigate,
}: {
  journey: DealerOrderJourney;
  showOriginalInvoice?: boolean;
  onNavigate?: (location: WorkspaceLocation) => void;
}) {
  const {
    dealer,
    order_number,
    order_line,
    status,
    hold_reason,
    owner_label,
    due_date,
    next_action,
    origin_invoice_number,
    origin_invoice_balance,
    origin_invoice_net_posted,
    disputed_balance,
    undisputed_balance,
    signed_delivery_reference,
    issued_invoice_number,
    issued_invoice_amount,
    issued_invoice_balance,
    currency,
  } = journey;
  const amounts = [
    ...(showOriginalInvoice
      ? [
          {
            label: "Posted to original invoice",
            amount: origin_invoice_net_posted,
          },
          { label: "Still overdue", amount: origin_invoice_balance },
        ]
      : []),
    { label: "Disputed", amount: disputed_balance },
    { label: "Undisputed", amount: undisputed_balance },
  ].filter(({ amount }) => amount !== null);
  const links = [
    {
      record: showOriginalInvoice ? journey.origin_invoice_record : null,
      workflow: "collections",
      label: `Open original invoice ${origin_invoice_number}`,
    },
    {
      record: journey.order_record,
      workflow: "orders",
      label: `Open order ${order_number}`,
    },
    {
      record: issued_invoice_number ? journey.issued_invoice_record : null,
      workflow: "collections",
      label: `Open new invoice ${issued_invoice_number}`,
    },
  ] as const;

  return (
    <article className="linked-dealer-order">
      <header>
        <h3>
          {showOriginalInvoice && `${dealer} · `}Order {order_number}
        </h3>
        <span className="linked-dealer-order__meta">Line {order_line}</span>
      </header>
      <p className="linked-dealer-order__stage">{stageLabels[status]}</p>
      {showOriginalInvoice && <p>Original invoice {origin_invoice_number}</p>}
      {showOriginalInvoice && origin_invoice_balance === null && (
        <p>Overdue balance awaiting bank verification</p>
      )}
      {amounts.length > 0 && (
        <dl className="linked-dealer-order__amounts">
          {amounts.map(
            ({ label, amount }) =>
              amount !== null && (
                <div key={label}>
                  <dt>{label}</dt>
                  <dd>{formatAmount(amount, currency)}</dd>
                </div>
              ),
          )}
        </dl>
      )}
      <dl className="linked-dealer-order__details">
        <div>
          <dt>
            {["on_hold", "ready_for_finance", "evidence_requested"].includes(
              status,
            )
              ? "Credit hold reason"
              : "Original credit hold"}
          </dt>
          <dd>{hold_reason}</dd>
        </div>
        <div>
          <dt>Owner</dt>
          <dd>
            {owner_label}
            {due_date && (
              <>
                {" "}
                · Due <FollowUpDate value={due_date} />
              </>
            )}
          </dd>
        </div>
        <div>
          <dt>Next step</dt>
          <dd>{next_action}</dd>
        </div>
        {signed_delivery_reference && (
          <div>
            <dt>Signed delivery</dt>
            <dd>{signed_delivery_reference}</dd>
          </div>
        )}
        {issued_invoice_number && (
          <div>
            <dt>New invoice</dt>
            <dd>{issued_invoice_number}</dd>
          </div>
        )}
        {issued_invoice_amount != null && (
          <div>
            <dt>New invoice amount</dt>
            <dd>{formatAmount(issued_invoice_amount, currency)}</dd>
          </div>
        )}
        {issued_invoice_number && (
          <div>
            <dt>New invoice balance</dt>
            <dd>
              {issued_invoice_balance === null
                ? "Awaiting bank verification"
                : formatAmount(issued_invoice_balance, currency)}
            </dd>
          </div>
        )}
      </dl>
      {links.some(({ record }) => record) && (
        <div className="linked-dealer-order__links">
          {links.map(({ record, workflow, label }) => {
            if (!record) return null;
            const location: WorkspaceLocation = {
              section: "workflow",
              workflow,
              subscriptionId: record.subscription_id,
              caseId: record.case_id,
            };
            return (
              <a
                key={label}
                href={workspaceHref(location)}
                onClick={(event) => {
                  if (
                    !onNavigate ||
                    event.button !== 0 ||
                    event.metaKey ||
                    event.ctrlKey ||
                    event.shiftKey ||
                    event.altKey
                  )
                    return;
                  event.preventDefault();
                  onNavigate(location);
                }}
              >
                {label}
                <ProductIcon name="forward" size={16} />
              </a>
            );
          })}
        </div>
      )}
    </article>
  );
}
