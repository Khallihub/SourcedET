/** AI text whose [12] marks become the numbers of the sources listed below it.
    Give `anchor` to make each number jump to its source. */
export function Cited(props: { text: string; ids: number[]; anchor?: (id: number) => string }) {
  return props.text.split(/\s*(\[\d+\])/).map((part, i) => {
    const id = Number(/^\[(\d+)\]$/.exec(part)?.[1]);
    if (!id) return part;
    const n = props.ids.indexOf(id) + 1;
    if (!n) return null;
    return props.anchor ? (
      <a key={i} className="num" href={props.anchor(id)}>{n}</a>
    ) : (
      <span key={i} className="num">{n}</span>
    );
  });
}
