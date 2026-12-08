import { Search } from "lucide-react";

/** The search field above a document list. The screen filters its loaded rows with `matchesSearch`. */
export function SearchBox({
  value,
  onChange,
  label,
  placeholder,
}: {
  value: string;
  onChange: (value: string) => void;
  label: string;
  placeholder: string;
}) {
  return (
    <label className="mb-3 flex h-10 max-w-sm items-center gap-2 rounded-sm border border-rule bg-leaf px-3">
      <Search className="size-4 text-muted" aria-hidden />
      <span className="sr-only">{label}</span>
      <input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="w-full bg-transparent text-sm outline-none placeholder:text-faint"
      />
    </label>
  );
}
