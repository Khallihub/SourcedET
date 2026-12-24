// All dark enough for white letters.
const COLORS = [
  "#0b7a5e", "#7c3aed", "#0f4c81", "#b45309", "#b91c1c", "#1d4ed8", "#0e7490", "#334155", "#4d7c0f",
];

/** A coloured circle with the outlet's initials. The name always stands next to it as text. */
export function OutletMark({ name }: { name: string }) {
  const words = name.replace(/^The /, "").split(/\s+/).filter((w) => w.length > 2);
  const initials = words.length > 1 ? words.slice(0, 2).map((w) => w[0]).join("") : name.slice(0, 2);
  const sum = [...name].reduce((n, c) => (n * 31 + c.codePointAt(0)!) % 9973, 7);
  return (
    <span className="mark" style={{ background: COLORS[sum % COLORS.length] }} aria-hidden="true">
      {initials.toUpperCase()}
    </span>
  );
}
