export function formatNumber(value: number): string {
  return value.toLocaleString("en-US");
}

export function formatDate(value: string): string {
  const timestamp = /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:\.\d+)?$/.test(value)
    ? value.replace(" ", "T") + "Z" : value;
  const date = new Date(timestamp);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("en-US", { year: "numeric", month: "short", day: "numeric" }).format(date);
}

export function formatMoney(value: number, digits = 4): string {
  return "$" + value.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

// Costs shown to readers: two decimals, and a floor label for amounts below one cent.
export function formatCost(value: number): string {
  if (value > 0 && value < 0.01) return "under " + formatMoney(0.01, 2);
  return formatMoney(value, 2);
}

export const GRADE_LABELS = {
  correct: "Correct",
  partly: "Partly",
  not_yet: "Not yet",
} as const;

export const QUIZ_LEVEL_LABELS = {
  recall: "Recall",
  explain: "Explain",
  apply: "Apply",
} as const;

export const DECONSTRUCT_KIND_LABELS = {
  result: "Result",
  parts: "Parts",
  basis: "Basis",
  change: "Change",
} as const;

export const CANDIDATE_KIND_LABELS = {
  code: "Code block",
  shell: "Interactive shell",
  worked: "Worked example",
} as const;

export const COLOR_LABELS = {
  yellow: "Yellow",
  green: "Green",
  blue: "Blue",
} as const;

export const RECALL_STATUS_LABELS = {
  recalled: "Recalled",
  partly: "Partly recalled",
  missed: "Missed",
} as const;

const SETTING_VALUE_LABELS: Record<string, string> = {
  low: "Low",
  medium: "Medium",
  high: "High",
  none: "None",
  default: "Default",
  fast: "Fast",
  auto: "Automatic",
  first: "First request",
  cached: "Cached",
  uncached: "No cache",
};

export function settingLabel(value: string | null | undefined): string {
  if (!value) return "—";
  return SETTING_VALUE_LABELS[value] ?? value;
}

export function languageName(value: string | null | undefined): string {
  if (value === "vi") return "Vietnamese";
  if (value === "en") return "English";
  return value ?? "Unknown";
}

export function localizeServerText(value: string, fallback?: string): string {
  return value.trim() ? value : (fallback ?? "");
}
