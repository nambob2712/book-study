import { localizeServerText, t } from "../locale";
import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import type { Model } from "../types";

interface ModelMenuProps {
  models: Model[];
  selected: string;
  disabled?: boolean;
  onSelect: (id: string) => void;
}

export default function ModelMenu({ models, selected, disabled, onSelect }: ModelMenuProps) {
  const current = models.find((model) => model.id === selected);
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger className="model-trigger" disabled={disabled} aria-label={t("Chọn model chat")}>
        <span className="model-trigger-caption">{t("Model chat")}</span>
        <strong>{(current?.label ?? selected) || t("Chưa chọn")}</strong>
        <span aria-hidden="true">⌄</span>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content className="model-menu" align="end" sideOffset={5}>
          {models.filter((model) => model.can_chat).map((model) => (
            <DropdownMenu.Item key={model.id} className="model-option" disabled={!model.enabled}
              data-selected={selected === model.id || undefined}
              onSelect={() => onSelect(model.id)} title={model.enabled ? model.provider : model.reason ? localizeServerText(model.reason) : t("Chưa có key")}>
              <span>
                <strong>{model.label}</strong>
                <small>{model.provider}{model.enabled ? "" : " · " + (model.reason ? localizeServerText(model.reason) : t("Chưa có key"))}</small>
              </span>
              {selected === model.id ? <span aria-hidden="true">✓</span> : null}
            </DropdownMenu.Item>
          ))}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
