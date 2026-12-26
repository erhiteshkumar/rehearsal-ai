"use client";

import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { Icon } from "./ui";

export type Option<T extends string> = { value: T; label: string };

/** A menu in the app's style. Focus stays on the button, and works like a native select for keyboards and screen readers. */
export default function Select<T extends string>({ label, value, options, onChange }: {
  label: string; value: T; options: Option<T>[]; onChange: (value: T) => void;
}) {
  const id = useId();
  const selected = Math.max(options.findIndex((option) => option.value === value), 0);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(selected);
  const list = useRef<HTMLUListElement>(null);
  const typed = useRef({ text: "", at: 0 });

  useEffect(() => {
    if (open) list.current?.children[active]?.scrollIntoView({ block: "nearest" });
  }, [open, active]);

  function show(index = selected) {
    setActive(index);
    setOpen(true);
  }

  function choose(index: number) {
    setOpen(false);
    if (options[index].value !== value) onChange(options[index].value);
  }

  function onKeyDown(event: KeyboardEvent) {
    const { key } = event;
    if (event.ctrlKey || event.metaKey || (event.altKey && !key.startsWith("Arrow"))) return;
    const now = Date.now();
    const typing = now - typed.current.at < 700 && typed.current.text !== "";
    if (key.length === 1 && (key !== " " || typing)) {
      event.preventDefault();
      typed.current = { text: (typing ? typed.current.text : "") + key.toLowerCase(), at: now };
      const match = options.findIndex((option) => option.label.toLowerCase().startsWith(typed.current.text));
      if (match >= 0) show(match);
      else if (!open) show();
      return;
    }
    const last = options.length - 1;
    const moves: Record<string, number> = {
      ArrowDown: Math.min(active + 1, last), ArrowUp: Math.max(active - 1, 0), Home: 0, End: last,
    };
    if (key in moves) {
      event.preventDefault();
      if (open) setActive(moves[key]);
      else show(key === "Home" || key === "End" ? moves[key] : selected);
    } else if (key === "Enter" || key === " ") {
      event.preventDefault();
      if (open) choose(active);
      else show();
    } else if (key === "Escape" && open) {
      event.preventDefault();
      setOpen(false);
    }
  }

  return (
    // On a phone the list lines up with the row instead, so it cannot run off the screen. The parent must be `relative`.
    <div className="sm:relative">
      <button type="button" role="combobox" aria-label={label} aria-haspopup="listbox" aria-expanded={open} aria-controls={`${id}-list`}
        aria-activedescendant={open ? `${id}-${active}` : undefined}
        onClick={() => (open ? setOpen(false) : show())} onKeyDown={onKeyDown} onBlur={() => setOpen(false)}
        className={`inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-lg border px-3 font-semibold text-brand hover:border-brand hover:bg-relieved-wash ${open ? "border-brand bg-relieved-wash" : "border-line bg-white"}`}>
        {options[selected]?.label}
        <Icon name="chevron" className={`motion-safe:transition-transform ${open ? "rotate-180" : ""}`} />
      </button>
      <ul ref={list} id={`${id}-list`} role="listbox" aria-label={label} hidden={!open}
        className="absolute left-0 top-full z-20 mt-2 max-h-96 min-w-56 overflow-y-auto rounded-xl border border-line bg-white p-1.5 shadow-lg">
        {options.map((option, index) => (
          <li key={option.value} id={`${id}-${index}`} role="option" aria-selected={index === selected}
            // Keep focus on the button, so its blur does not close the list before the click.
            onMouseDown={(event) => event.preventDefault()} onMouseMove={() => index !== active && setActive(index)} onClick={() => choose(index)}
            className={`flex min-h-11 cursor-pointer items-center justify-between gap-4 rounded-lg px-3 ${index === active ? "bg-relieved-wash" : ""} ${index === selected ? "font-semibold text-brand" : "font-medium text-ink"}`}>
            {option.label}
            {index === selected && <Icon name="check" />}
          </li>
        ))}
      </ul>
    </div>
  );
}
