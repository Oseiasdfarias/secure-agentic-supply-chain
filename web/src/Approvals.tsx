import { useCallback, useEffect, useState } from "react";
import { api, type Approval, type Decision } from "./api";
import { remaining } from "./format";

const POLL_MS = 15_000;

type Outcome = { decision: Decision; by: string } | { error: string };

// The supervisor's queue of writes the agent asked for. Deciding is a human action: no tool can reach it.
export function Approvals({ refreshKey, onCount }: { refreshKey: number; onCount: (n: number) => void }) {
  const [items, setItems] = useState<Approval[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [pending, setPending] = useState<string | null>(null);
  const [outcomes, setOutcomes] = useState<Record<string, Outcome>>({});

  const load = useCallback(async () => {
    const { status, body } = await api.approvals();
    setLoading(false);
    if (status !== 200) {
      setError(body.detail ?? `could not load approvals (${status})`);
      return;
    }
    setError("");
    const list = body.approvals ?? [];
    setItems(list);
    onCount(list.length);
  }, [onCount]);

  useEffect(() => {
    load();
    const timer = window.setInterval(load, POLL_MS);
    return () => window.clearInterval(timer);
  }, [load, refreshKey]);

  const decide = async (item: Approval, decision: Decision) => {
    setPending(item.approval_id);
    const { status, body } = await api.decide(item.approval_id, decision);
    setPending(null);
    setOutcomes((o) => ({
      ...o,
      [item.approval_id]:
        status === 200 ? { decision, by: body.decided_by ?? "" } : { error: body.detail ?? `failed (${status})` },
    }));
    load();
  };

  const decided = Object.entries(outcomes);
  return (
    <section className="panel" aria-labelledby="approvals-title">
      <div className="panel-head">
        <h2 id="approvals-title">Pending approvals</h2>
        <span className="count" aria-label={`${items.length} pending`}>{items.length}</span>
      </div>
      <p className="hint">Writes the agent asked for. Nothing is ordered until you approve. Requests expire after 24 h.</p>
      {loading && <p className="empty">Loading…</p>}
      {!loading && error && <p className="alert bad" role="alert">{error}</p>}
      {!loading && !error && items.length === 0 && <p className="empty">No pending requests.</p>}
      <ul className="queue">
        {items.map((item) => (
          <li key={item.approval_id} className="card">
            <div className="card-row">
              <span className="what">
                <span className="kind">Reorder</span>
                <span className="mono">{item.sku}</span>
                <span className="num qty">× {item.qty.toLocaleString()}</span>
              </span>
              <span className="status pending">Pending</span>
            </div>
            <dl className="facts">
              <dt>Requested by</dt>
              <dd className="mono">{item.requested_by}</dd>
              <dt>Expires in</dt>
              <dd className="num">{remaining(item.expires_at)}</dd>
              {item.evidence?.stock !== undefined && (
                <>
                  <dt>Stock when requested</dt>
                  <dd className="num">
                    {item.evidence.stock.toLocaleString()} (reorder at {item.evidence.reorder_point?.toLocaleString()})
                  </dd>
                </>
              )}
              {item.evidence?.supplier_id && (
                <>
                  <dt>Supplier</dt>
                  <dd className="mono">{item.evidence.supplier_id}</dd>
                </>
              )}
              <dt>Approval id</dt>
              <dd className="mono" title="also the write's idempotency key">{item.approval_id.slice(0, 10)}…</dd>
            </dl>
            <div className="actions">
              <button className="btn primary small" disabled={pending !== null} onClick={() => decide(item, "approve")}
                      aria-label={`Approve reorder of ${item.qty} units of ${item.sku}`}>
                Approve
              </button>
              <button className="btn small" disabled={pending !== null} onClick={() => decide(item, "reject")}
                      aria-label={`Reject reorder of ${item.qty} units of ${item.sku}`}>
                Reject
              </button>
            </div>
          </li>
        ))}
      </ul>
      {decided.length > 0 && (
        <div className="log" aria-live="polite">
          <h3>Decided in this session</h3>
          <ul>
            {decided.map(([id, o]) => (
              <li key={id}>
                <span className="mono">#{id.slice(0, 10)}</span>{" "}
                {"error" in o ? (
                  <span className="status rejected">{o.error}</span>
                ) : (
                  <span className={`status ${o.decision === "approve" ? "approved" : "rejected"}`}>
                    {o.decision === "approve" ? "Approved" : "Rejected"} · {o.by}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
