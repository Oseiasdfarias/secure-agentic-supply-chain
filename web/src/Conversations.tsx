import { useState } from "react";
import { api, type Conversation } from "./api";
import { groupByDay } from "./conversations";

/** The signed-in person's saved conversations: open, rename, delete. */
export function Conversations({ items, error, open, disabled, onOpen, onNew, onChanged, onDeleted }: {
  items: Conversation[] | null; // null: loading
  error: string;
  open: string;
  disabled: boolean; // an answer is being prepared: stay in its conversation
  onOpen: (id: string) => void;
  onNew: () => void;
  onChanged: () => void;
  onDeleted: (id: string) => void;
}) {
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [confirming, setConfirming] = useState<string | null>(null);
  const [failure, setFailure] = useState("");

  const rename = async (id: string) => {
    setEditing(null);
    if (!draft.trim()) return;
    const { status, body } = await api.rename(id, draft.trim());
    setFailure(status === 200 ? "" : body.detail ?? `Could not rename (${status})`);
    onChanged();
  };

  const remove = async (id: string) => {
    setConfirming(null);
    const { status, body } = await api.forget(id);
    if (status === 200 || status === 404) {
      setFailure("");
      onDeleted(id);
    } else setFailure(body.detail ?? `Could not delete (${status})`);
  };

  return (
    <nav className="conversations" aria-label="Conversations">
      <button className="btn primary wide" onClick={onNew} disabled={disabled}>New conversation</button>
      {(error || failure) && <p className="alert bad" role="alert">{error || failure}</p>}
      {items === null && !error && <p className="empty">Loading…</p>}
      {items?.length === 0 && <p className="empty">Your conversations will be listed here for 30 days.</p>}
      <div className="conversation-list">
        {groupByDay(items ?? []).map((group) => (
          <section key={group.label} aria-label={group.label}>
            <h3>{group.label}</h3>
            <ul>
              {group.items.map((c) => (
                <li key={c.id} className={c.id === open ? "open" : ""}>
                  {editing === c.id ? (
                    <form onSubmit={(e) => { e.preventDefault(); rename(c.id); }}>
                      <input value={draft} onChange={(e) => setDraft(e.target.value)} maxLength={80} autoFocus
                             aria-label="Conversation title" onBlur={() => rename(c.id)}
                             onKeyDown={(e) => { if (e.key === "Escape") { setDraft(""); setEditing(null); } }} />
                    </form>
                  ) : confirming === c.id ? (
                    <div className="confirm" role="group" aria-label={`Delete ${c.title}?`}>
                      <span>Delete for good?</span>
                      <button className="btn small danger" onClick={() => remove(c.id)} autoFocus>Delete</button>
                      <button className="btn small" onClick={() => setConfirming(null)}>Keep</button>
                    </div>
                  ) : (
                    <>
                      <button className="title" onClick={() => onOpen(c.id)} disabled={disabled && c.id !== open}
                              aria-current={c.id === open ? "true" : undefined} title={c.title}>
                        {c.title}
                      </button>
                      <span className="tools">
                        <button className="icon" onClick={() => { setDraft(c.title); setEditing(c.id); }}
                                aria-label={`Rename ${c.title}`} title="Rename">✎</button>
                        <button className="icon" onClick={() => setConfirming(c.id)} disabled={disabled}
                                aria-label={`Delete ${c.title}`} title="Delete">✕</button>
                      </span>
                    </>
                  )}
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </nav>
  );
}
