import { formatCost, formatMoney, languageName, localizeServerText, normalizeLanguage, setLanguage, t } from "../locale";
import type { AppLanguage } from "../locale";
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
  const [appLanguage, setAppLanguage] = useState<AppLanguage>("vi");
  const [reprocessModel, setReprocessModel] = useState("");
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [estimate, setEstimate] = useState<Estimate | null>(null);
  const [busy, setBusy] = useState(false);
  const settingsWriteInFlight = useRef(false);
  const reprocessEstimateButtonRef = useRef<HTMLButtonElement>(null);
  const [error, setError] = useState("");

  useEffect(() => setIngestModel(settings?.default_ingest_model ?? ""), [settings?.default_ingest_model]);
  useEffect(() => setChatModel(settings?.default_chat_model ?? ""), [settings?.default_chat_model]);
  useEffect(() => setAppLanguage(normalizeLanguage(settings?.app_language)), [settings?.app_language]);

  const changeLanguage = async (language: AppLanguage): Promise<void> => {
    if (!settings || busy || settingsWriteInFlight.current) return;
    settingsWriteInFlight.current = true;
    setBusy(true);
    const previous = appLanguage;
    setAppLanguage(language);
    setLanguage(language);
    setError("");
    try {
      onUpdated(await api.updateSettings({
        default_ingest_model: settings.default_ingest_model,
        default_chat_model: settings.default_chat_model,
        app_language: language,
      }));
    } catch (reason) {
      setAppLanguage(previous);
      setLanguage(previous);
      setError(reason instanceof Error ? reason.message : t("Không lưu được ngôn ngữ."));
    } finally {
      settingsWriteInFlight.current = false;
      setBusy(false);
    }
  };
  useEffect(() => setReprocessModel(book?.ingest_model ?? settings?.default_ingest_model ?? ""), [book?.id, book?.ingest_model, settings?.default_ingest_model]);

  const activeIngestModel = book?.ingest_model || ingestModel;
  const activeChatModel = book?.chat_model || chatModel;
  const ingestProvider = effortProvider(activeIngestModel, models);
  const chatProvider = effortProvider(activeChatModel, models);
  const ingestEffort = ingestProvider === "anthropic" ? settings?.anthropic_effort : settings?.reasoning_effort;
  const chatEffort = chatProvider === "anthropic" ? settings?.anthropic_effort : settings?.reasoning_effort;
  const alternateRouter = chatProvider === "openai" && models.some((model) => model.id === "claude-haiku-5-5" && model.enabled);
  const effortLabel = (value: string | undefined, provider: "anthropic" | "openai") =>
    <>{t(value ?? "—")} <span className="text-muted">· {provider === "anthropic" ? "Anthropic" : "OpenAI"}</span></>;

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
      setError(reason instanceof Error ? reason.message : t("Không lưu được cài đặt."));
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
      setError(reason instanceof Error ? reason.message : t("Không lấy được ước tính cho lần xử lý lại."));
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
      setError(reason instanceof Error ? reason.message : t("Không bắt đầu xử lý lại được."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <DialogShell open={open} onOpenChange={(value) => { if (!value) onClose(); }} title={t("Cài đặt")} description={t("Ngôn ngữ, model và chi phí.")} wide returnFocusTo={returnFocusTo}>
        <div className="dialog-body settings-body">
          {error ? <p className="notice-error" role="alert">{error}</p> : null}
          {!settings ? <p className="text-muted">{t('Đang tải cài đặt…')}</p> : (
            <>
              <section>
                <h3 className="section-title">{t('Ngôn ngữ ứng dụng')}</h3>
                <label className="field-label">{t('Ngôn ngữ giao diện và câu trả lời mới')}<select value={appLanguage} disabled={busy} onChange={(event) => void changeLanguage(event.target.value as AppLanguage)}>
                    <option value="vi">{t('Tiếng Việt')}</option>
                    <option value="en">{t('Tiếng Anh')}</option>
                  </select>
                </label>
              </section>
              {settings.providers.some((provider) => !provider.key_set) ? (
                <p className="notice-warning" role="status">{t("Chưa có key cho: ")}{settings.providers.filter((provider) => !provider.key_set).map((provider) => provider.id).join(", ")}. {t("Các tính năng dùng model đó sẽ tạm khoá.")}</p>
              ) : null}
              <section>
                <h3 className="section-title">{t('Model mặc định')}</h3>
                <div className="settings-grid">
                  <label className="field-label">{t('Phân tích sách')}<select value={ingestModel} disabled={busy} onChange={(event) => void saveModels(event.target.value, chatModel)}>
                      {models.filter((model) => model.can_ingest).map((model) => (
                        <option key={model.id} value={model.id} disabled={!model.enabled}>{model.label}{model.enabled ? "" : " · " + (model.reason ? localizeServerText(model.reason) : t("Chưa có key"))}</option>
                      ))}
                    </select>
                  </label>
                  <label className="field-label">{t("Chat")}
                    <select value={chatModel} disabled={busy} onChange={(event) => void saveModels(ingestModel, event.target.value)}>
                      {models.filter((model) => model.can_chat).map((model) => (
                        <option key={model.id} value={model.id} disabled={!model.enabled}>{model.label}{model.enabled ? "" : " · " + (model.reason ? localizeServerText(model.reason) : t("Chưa có key"))}</option>
                      ))}
                    </select>
                  </label>
                </div>
              </section>
              <details className="settings-advanced">
                <summary>{t("Nâng cao")}</summary>
                  {book ? (
                    <section>
                      <h3 className="section-title">{t('Xử lý lại sách đang mở')}</h3>
                      {book.ingest_model_unavailable ? <p className="notice-error" role="status">{t('Model phân tích trước đây không còn trong ứng dụng. Chọn model OpenAI và xác nhận ước tính để xử lý tiếp.')}</p> : null}
                      <p className="text-sm text-muted">{t("Ngôn ngữ bản đồ học: ")}{languageName(studyLanguage)}. {t("Xử lý lại sẽ đọc lại PDF, cập nhật văn bản và chỉ mục, rồi tạo lại bản đồ học sau khi xác nhận ước tính. Bạn có thể giữ nguyên model; lượt gọi model có thể phát sinh chi phí.")}</p>
                      <div className="mt-3 flex flex-wrap items-end gap-3">
                        <label className="field-label min-w-48">{t('Model phân tích')}<select value={reprocessModel} onChange={(event) => setReprocessModel(event.target.value)}>
                            {models.filter((model) => model.can_ingest).map((model) => (
                              <option key={model.id} value={model.id} disabled={!model.enabled}>{model.label}{model.enabled ? "" : " · " + (model.reason ? localizeServerText(model.reason) : t("Chưa có key"))}</option>
                            ))}
                          </select>
                        </label>
                        <button ref={reprocessEstimateButtonRef} className="button-secondary" disabled={busy || !reprocessModel || !models.find((model) => model.id === reprocessModel)?.enabled}
                          onClick={prepareReprocess}>{t('Xem ước tính và xác nhận')}</button>
                      </div>
                      {typeof book.cost_usd === "number" ? <p className="mt-2 text-sm text-muted">{t("Chi phí đã ghi cho sách này: ")}{money(book.cost_usd)}</p> : null}
                    </section>
                  ) : null}
                  {typeof settings.total_cost_usd === "number" && typeof settings.max_spend_usd === "number" ? (
                    <section>
                      <h3 className="section-title">{t('Ngân sách API')}</h3>
                      <p className="text-sm text-ink">
                        {t("Đã tính vào giới hạn ")}{budgetMoney(settings.total_cost_usd)} / {budgetMoney(settings.max_spend_usd)}{t("; còn tối đa ")}{formatCost(Math.max(0, settings.max_spend_usd - settings.total_cost_usd))}.
                      </p>
                    </section>
                  ) : null}
                <p className="mt-2 text-sm text-muted">{t("Key được lưu trong tệp .env ở backend. Giao diện chỉ hiển thị trạng thái.")}</p>
                {typeof settings.total_cost_usd === "number" && typeof settings.max_spend_usd === "number"
                  ? <p className="mt-2 text-sm text-muted">{t('Tổng này có thể gồm chi phí ước tính của lượt lỗi, tính trên toàn bộ lịch sử và không tự đặt lại. Lượt đang xử lý có thể tạm giữ thêm ngân sách.')}</p> : null}
                <section>
                  <h3 className="section-title">{t('Nhà cung cấp')}</h3>
                  <div className="provider-list">
                    {settings.providers.map((provider) => (
                      <div key={provider.id} className="provider-row">
                        <strong>{provider.id}</strong>
                        <span className={provider.key_set ? "text-ink" : "text-muted"}>{provider.key_set ? t("Đã có key") : t("Chưa có key")}</span>
                      </div>
                    ))}
                  </div>
                  <p className="mt-2 text-sm text-muted">{t('Để thêm key, điền vào .env rồi khởi động lại ứng dụng.')}</p>
                </section>
                <section>
                  <h3 className="section-title">{t('Cách xử lý yêu cầu')}</h3>
                  <dl className="settings-runtime-list">
                    <div><dt>{t('Phân tích sách')}</dt><dd>{effortLabel(ingestEffort?.ingest, ingestProvider)}</dd></div>
                    <div><dt>{t("Chat")}</dt><dd>{effortLabel(chatEffort?.chat, chatProvider)}</dd></div>
                    <div><dt>{t("Think deeper")}</dt><dd>{effortLabel(chatEffort?.deep, chatProvider)}</dd></div>
                    <div><dt>{t('Chọn phạm vi câu hỏi')}</dt><dd>{effortLabel(chatEffort?.router, chatProvider)}
                      {alternateRouter ? <> / {effortLabel(settings.anthropic_effort?.router, "anthropic")}</> : null}</dd></div>
                    {chatProvider === "openai" ? <div><dt>{t('Chế độ dịch vụ chat')}</dt><dd>{t(settings.service_tier_chat ?? "—")} · OpenAI</dd></div> : null}
                  </dl>
                  <p className="mt-2 text-sm text-muted">{t('Các giá trị này được đọc từ .env khi khởi động ứng dụng.')}</p>
                </section>
                <section>
                  <h3 className="section-title">{t('Giá tham khảo')}</h3>
                  <p className="text-sm text-muted">{t('USD / 1 triệu token. Chi phí thực tế phụ thuộc usage được ghi ở backend.')}</p>
                  <div className="price-wrap">
                    <table className="price-table">
                      <thead><tr><th scope="col">{t("Model")}</th><th scope="col">{t('Đầu vào')}</th><th scope="col">{t('Đầu vào cache')}</th><th scope="col">{t('Đầu ra')}</th></tr></thead>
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
      <DialogShell open={confirmOpen} onOpenChange={setConfirmOpen} title={t("Xác nhận xử lý lại")} description={t("Cấu trúc học của sách sẽ được tạo lại bằng model đã chọn.")}
        returnFocusTo={() => reprocessEstimateButtonRef.current}>
        <div className="dialog-body space-y-3">
          <p className="text-ink">{t("Model")}: <strong>{models.find((model) => model.id === reprocessModel)?.label ?? reprocessModel}</strong></p>
          <p className="text-sm text-muted">{t("Ước tính: ")}{money(estimate?.cost_usd)}. {t("Đây không phải chi phí đã phát sinh.")}</p>
          {error ? <p className="notice-error" role="alert">{error}</p> : null}
        </div>
        <div className="dialog-actions">
          <button className="button-secondary" onClick={() => setConfirmOpen(false)}>{t('Quay lại')}</button>
          <button className="button-primary" disabled={busy || !estimate} onClick={reprocess}>{busy ? t("Đang bắt đầu…") : t("Xử lý lại")}</button>
        </div>
      </DialogShell>
    </>
  );
}
