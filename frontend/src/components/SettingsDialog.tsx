import { formatCost, formatMoney, languageName, localizeServerText, settingLabel } from "../locale";
import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { Book, Estimate, Model, Settings } from "../types";
import DialogShell from "./DialogShell";

interface SettingsDialogProps {
  open: boolean;
  onClose: () => void;
  settings: Settings | null;
  models: Model[];
  book: Book | null;
  studyLanguage: string | null;
  onUpdated: (settings: Settings) => void;
  onReprocessed: () => void;
  returnFocusTo?: () => HTMLElement | null;
}

function money(amount?: number | null): string {
  return typeof amount === "number" ? formatCost(amount) : "—";
}

// Used and limit round to cents; the remainder says "under one cent" instead of a misleading $0.00.
function budgetMoney(amount: number): string {
  return formatMoney(amount, 2);
}

function effortProvider(modelId: string, models: Model[]): "anthropic" | "openai" {
  // The browser fixture uses FakeProvider under the real Haiku model id.
  return modelId === "claude-haiku-5-5" || models.find((model) => model.id === modelId)?.provider === "anthropic"
    ? "anthropic" : "openai";
}

export default function SettingsDialog({
  open,
  onClose,
  settings,
  models,
  book,
  studyLanguage,
  onUpdated,
  onReprocessed,
  returnFocusTo,
}: SettingsDialogProps) {
  const [ingestModel, setIngestModel] = useState("");
  const [chatModel, setChatModel] = useState("");
  const [reprocessModel, setReprocessModel] = useState("");
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [estimate, setEstimate] = useState<Estimate | null>(null);
  const [busy, setBusy] = useState(false);
  const settingsWriteInFlight = useRef(false);
  const reprocessEstimateButtonRef = useRef<HTMLButtonElement>(null);
  const [error, setError] = useState("");

  useEffect(() => setIngestModel(settings?.default_ingest_model ?? ""), [settings?.default_ingest_model]);
  useEffect(() => setChatModel(settings?.default_chat_model ?? ""), [settings?.default_chat_model]);
  useEffect(() => setReprocessModel(book?.ingest_model ?? settings?.default_ingest_model ?? ""), [book?.id, book?.ingest_model, settings?.default_ingest_model]);

  const activeIngestModel = book?.ingest_model || ingestModel;
  const activeChatModel = book?.chat_model || chatModel;
  const ingestProvider = effortProvider(activeIngestModel, models);
  const chatProvider = effortProvider(activeChatModel, models);
  const ingestEffort = ingestProvider === "anthropic" ? settings?.anthropic_effort : settings?.reasoning_effort;
  const chatEffort = chatProvider === "anthropic" ? settings?.anthropic_effort : settings?.reasoning_effort;
  const alternateRouter = chatProvider === "openai" && models.some((model) => model.id === "claude-haiku-5-5" && model.enabled);
  const effortLabel = (value: string | undefined, provider: "anthropic" | "openai") =>
    <>{settingLabel(value)} <span className="text-muted">· {provider === "anthropic" ? "Anthropic" : "OpenAI"}</span></>;

  // A default model is saved the moment it is picked; a failed save puts the previous choice back.
  const saveModels = async (nextIngest: string, nextChat: string): Promise<void> => {
    if (!nextIngest || !nextChat || busy || settingsWriteInFlight.current) return;
    const previous = { ingest: ingestModel, chat: chatModel };
    settingsWriteInFlight.current = true;
    setBusy(true);
    setError("");
    setIngestModel(nextIngest);
    setChatModel(nextChat);
    try {
      onUpdated(await api.updateSettings({ default_ingest_model: nextIngest, default_chat_model: nextChat }));
    } catch (reason) {
      setIngestModel(previous.ingest);
      setChatModel(previous.chat);
      setError(reason instanceof Error ? reason.message : "Could not save settings.");
    } finally {
      settingsWriteInFlight.current = false;
      setBusy(false);
    }
  };

  const prepareReprocess = async (): Promise<void> => {
    if (!book || !reprocessModel) return;
    setBusy(true);
    setError("");
    try {
      setEstimate(await api.estimate(book.id, reprocessModel));
      setConfirmOpen(true);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not get a reprocessing estimate.");
    } finally {
      setBusy(false);
    }
  };

  const reprocess = async (): Promise<void> => {
    if (!book || !estimate) return;
    setBusy(true);
    setError("");
    try {
      await api.reprocess(book.id, reprocessModel);
      setConfirmOpen(false);
      onReprocessed();
      onClose();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not start reprocessing.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <DialogShell open={open} onOpenChange={(value) => { if (!value) onClose(); }} title="Settings" description="Models and cost." wide returnFocusTo={returnFocusTo}>
        <div className="dialog-body settings-body">
          {error ? <p className="notice-error" role="alert">{error}</p> : null}
          {!settings ? <p className="text-muted">Loading settings…</p> : (
            <>
              {settings.providers.some((provider) => !provider.key_set) ? (
                <p className="notice-warning" role="status">{"No key yet for: "}{settings.providers.filter((provider) => !provider.key_set).map((provider) => provider.id).join(", ")}. {"Features that use those models are unavailable until a key is added."}</p>
              ) : null}
              <section>
                <h3 className="section-title">Default models</h3>
                <div className="settings-grid">
                  <label className="field-label">Book analysis<select value={ingestModel} disabled={busy} onChange={(event) => void saveModels(event.target.value, chatModel)}>
                      {models.filter((model) => model.can_ingest).map((model) => (
                        <option key={model.id} value={model.id} disabled={!model.enabled}>{model.label}{model.enabled ? "" : " · " + (model.reason ? localizeServerText(model.reason) : "Key not set")}</option>
                      ))}
                    </select>
                  </label>
                  <label className="field-label">{"Chat"}
                    <select value={chatModel} disabled={busy} onChange={(event) => void saveModels(ingestModel, event.target.value)}>
                      {models.filter((model) => model.can_chat).map((model) => (
                        <option key={model.id} value={model.id} disabled={!model.enabled}>{model.label}{model.enabled ? "" : " · " + (model.reason ? localizeServerText(model.reason) : "Key not set")}</option>
                      ))}
                    </select>
                  </label>
                </div>
              </section>
              <details className="settings-advanced">
                <summary>Advanced</summary>
                  {book ? (
                    <section>
                      <h3 className="section-title">Reprocess open book</h3>
                      {book.ingest_model_unavailable ? <p className="notice-error" role="status">The previous analysis model is no longer available. Choose an OpenAI model and confirm the estimate to continue.</p> : null}
                      <p className="text-sm text-muted">{"Study map language: "}{languageName(studyLanguage)}. {"Reprocessing rereads the PDF, updates its text and index, then recreates the study map after you confirm the estimate. You can keep the same model; model calls may incur a cost."}</p>
                      <div className="mt-3 flex flex-wrap items-end gap-3">
                        <label className="field-label min-w-48">Analysis model<select value={reprocessModel} onChange={(event) => setReprocessModel(event.target.value)}>
                            {models.filter((model) => model.can_ingest).map((model) => (
                              <option key={model.id} value={model.id} disabled={!model.enabled}>{model.label}{model.enabled ? "" : " · " + (model.reason ? localizeServerText(model.reason) : "Key not set")}</option>
                            ))}
                          </select>
                        </label>
                        <button ref={reprocessEstimateButtonRef} className="button-secondary" disabled={busy || !reprocessModel || !models.find((model) => model.id === reprocessModel)?.enabled}
                          onClick={prepareReprocess}>Review estimate and confirm</button>
                      </div>
                      {typeof book.cost_usd === "number" ? <p className="mt-2 text-sm text-muted">{"Recorded cost for this book: "}{money(book.cost_usd)}</p> : null}
                    </section>
                  ) : null}
                  {typeof settings.total_cost_usd === "number" && typeof settings.max_spend_usd === "number" ? (
                    <section>
                      <h3 className="section-title">API budget</h3>
                      <p className="text-sm text-ink">
                        {"Counted toward the limit "}{budgetMoney(settings.total_cost_usd)} / {budgetMoney(settings.max_spend_usd)}{"; maximum remaining "}{formatCost(Math.max(0, settings.max_spend_usd - settings.total_cost_usd))}.
                      </p>
                    </section>
                  ) : null}
                <p className="mt-2 text-sm text-muted">Keys are stored in the backend .env file. This screen shows status only.</p>
                {typeof settings.total_cost_usd === "number" && typeof settings.max_spend_usd === "number"
                  ? <p className="mt-2 text-sm text-muted">This total may include estimated costs from failed requests, covers the full history, and does not reset automatically. Active requests may also reserve budget.</p> : null}
                <section>
                  <h3 className="section-title">Providers</h3>
                  <div className="provider-list">
                    {settings.providers.map((provider) => (
                      <div key={provider.id} className="provider-row">
                        <strong>{provider.id}</strong>
                        <span className={provider.key_set ? "text-ink" : "text-muted"}>{provider.key_set ? "Key set" : "Key not set"}</span>
                      </div>
                    ))}
                  </div>
                  <p className="mt-2 text-sm text-muted">To add a key, enter it in .env and restart the app.</p>
                </section>
                <section>
                  <h3 className="section-title">Request processing</h3>
                  <dl className="settings-runtime-list">
                    <div><dt>Book analysis</dt><dd>{effortLabel(ingestEffort?.ingest, ingestProvider)}</dd></div>
                    <div><dt>Chat</dt><dd>{effortLabel(chatEffort?.chat, chatProvider)}</dd></div>
                    <div><dt>Think deeper</dt><dd>{effortLabel(chatEffort?.deep, chatProvider)}</dd></div>
                    <div><dt>Question scope selection</dt><dd>{effortLabel(chatEffort?.router, chatProvider)}
                      {alternateRouter ? <> / {effortLabel(settings.anthropic_effort?.router, "anthropic")}</> : null}</dd></div>
                    {chatProvider === "openai" ? <div><dt>Chat service tier</dt><dd>{settingLabel(settings.service_tier_chat)} · OpenAI</dd></div> : null}
                  </dl>
                  <p className="mt-2 text-sm text-muted">These values are read from .env when the app starts.</p>
                </section>
                <section>
                  <h3 className="section-title">Reference prices</h3>
                  <p className="text-sm text-muted">USD per 1 million tokens. Actual cost depends on usage recorded by the backend.</p>
                  <div className="price-wrap">
                    <table className="price-table">
                      <thead><tr><th scope="col">Model</th><th scope="col">Input</th><th scope="col">Cached input</th><th scope="col">Output</th></tr></thead>
                      <tbody>{settings.prices.map((price) => (
                        <tr key={price.model_id}><td>{price.model_id}</td><td>{money(price.input)}</td><td>{money(price.cached_input)}</td><td>{money(price.output)}</td></tr>
                      ))}</tbody>
                    </table>
                  </div>
                </section>
              </details>
            </>
          )}
        </div>
      </DialogShell>
      <DialogShell open={confirmOpen} onOpenChange={setConfirmOpen} title="Confirm reprocessing" description="The book's study map will be recreated with the selected model."
        returnFocusTo={() => reprocessEstimateButtonRef.current}>
        <div className="dialog-body space-y-3">
          <p className="text-ink">{"Model"}: <strong>{models.find((model) => model.id === reprocessModel)?.label ?? reprocessModel}</strong></p>
          <p className="text-sm text-muted">{"Estimate: "}{money(estimate?.cost_usd)}. {"This is not a cost already incurred."}</p>
          {error ? <p className="notice-error" role="alert">{error}</p> : null}
        </div>
        <div className="dialog-actions">
          <button className="button-secondary" onClick={() => setConfirmOpen(false)}>Back</button>
          <button className="button-primary" disabled={busy || !estimate} onClick={reprocess}>{busy ? "Starting…" : "Reprocess"}</button>
        </div>
      </DialogShell>
    </>
  );
}
