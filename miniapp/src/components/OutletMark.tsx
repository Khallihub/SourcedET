// All dark enough for white letters.
const COLORS = [
  "#0b6b3e", "#6d3b8f", "#1f4e79", "#a3540a", "#b3261e", "#1f5fad", "#0e6e74", "#3b3530", "#5b7a12",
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
