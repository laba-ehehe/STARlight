import type { HowNode } from "../api/types";

/** HOW explanation: which rule concluded a fact, and from which facts. */
export function How({ node }: { node: HowNode }) {
  return (
    <ul className="how">
      <HowItem node={node} />
    </ul>
  );
}

function HowItem({ node }: { node: HowNode }) {
  return (
    <li>
      <code>{node.fact.text}</code>{" "}
      <span className="muted">
        {node.rule
          ? `by ${node.rule} (${node.rule_name})`
          : `observed by ${node.observed_by ?? "input"}`}
      </span>
      {node.because && node.because.length > 0 && (
        <ul>
          {node.because.map((child, i) => (
            <HowItem key={i} node={child} />
          ))}
        </ul>
      )}
    </li>
  );
}
