import { Component } from "react";
import type { ReactNode } from "react";
import { t } from "../locale";
import DialogShell from "./DialogShell";

interface LazyErrorBoundaryProps {
  children: ReactNode;
  message: string;
  open?: boolean;
  title?: string;
  onClose?: () => void;
  returnFocusTo?: () => HTMLElement | null;
}

export default class LazyErrorBoundary extends Component<LazyErrorBoundaryProps, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError(): { failed: boolean } {
    return { failed: true };
  }

  render() {
    if (!this.state.failed) return this.props.children;
    if (this.props.open === false) return null;
    const error = <div className="notice-error m-5" role="alert">
      <span>{this.props.message}</span>
      <button className="button-secondary" onClick={() => window.location.reload()}>{t("Thử lại")}</button>
    </div>;
    return this.props.title && this.props.onClose
      ? <DialogShell open onOpenChange={(open) => { if (!open) this.props.onClose?.(); }}
          title={this.props.title} returnFocusTo={this.props.returnFocusTo}>{error}</DialogShell>
      : error;
  }
}
