import type { HowNode, TimeSpan, WhyNot as WhyNotData } from "../api/types";

interface Jump {
  onSeek?: (span: TimeSpan) => void;
  place?: (span: TimeSpan) => string;
}

/** HOW explanation: which rule concluded a fact, and from which facts. */
export function How({ node, ...jump }: { node: HowNode } & Jump) {
  return (
    <ul className="how">
      <HowItem node={node} {...jump} />
    </ul>
  );
}

function HowItem({ node, onSeek, place }: { node: HowNode } & Jump) {
  const span = node.fact.span;
  return (
    <li>
      <code>{node.fact.text}</code>{" "}
      <span className="muted">
        {node.rule
          ? `by ${node.rule} (${node.rule_name})`
          : `observed by ${node.observed_by ?? "input"}`}
      </span>{" "}
      {span && onSeek && place && (
        <button type="button" className="link" onClick={() => onSeek(span)}>
          {place(span)}
        </button>
      )}
      {node.because && node.because.length > 0 && (
        <ul>
          {node.because.map((child, i) => (
            <HowItem key={i} node={child} onSeek={onSeek} place={place} />
          ))}
        </ul>
      )}
    </li>
  );
}

/** WHY NOT explanation: what kept a criterion from being rated strong. */
export function WhyNot({ why, ...jump }: { why: WhyNotData } & Jump) {
  return (
    <div>
      <p>
        <strong>Not strong because</strong>
      </p>
      <ul className="how">
        {why.reasons.map((r, i) => (
          <li key={i}>
            {r.rule && `${r.rule}: `}
            {r.condition && (
              <>
                <code>{r.condition}</code> does not hold,{" "}
              </>
            )}
            {r.reason}
            {r.all_blocking_how && r.all_blocking_how.length > 0 && (
              <ul>
                {r.all_blocking_how.map((node, k) => (
                  <HowItem key={k} node={node} {...jump} />
                ))}
              </ul>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
