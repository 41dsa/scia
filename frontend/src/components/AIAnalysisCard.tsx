import type { Analysis } from "../api/types";
import { KV, Section } from "./DetailDrawer";

const IMPACT: Record<string, string> = { production: "生产", delivery: "交付", cost: "成本" };

export function AIAnalysisCard({ analysis }: { analysis: Analysis }) {
  return (
    <div>
      <Section title="风险等级">
        <div className="ai-level">{analysis.risk_level}</div>
        <p className="muted">置信度 {(analysis.confidence * 100).toFixed(0)}% · {analysis.provider === "dify" ? "Dify" : "Mock 规则分析"} · {analysis.analyzed_at}</p>
      </Section>
      <Section title="风险摘要"><p>{analysis.summary}</p></Section>
      <Section title="根因分析">
        <ol>{analysis.root_causes.map((item) => <li key={item}>{item}</li>)}</ol>
      </Section>
      <Section title="影响分析">
        <KV items={Object.entries(analysis.impact).map(([key, value]) => ({ label: IMPACT[key] ?? key, value }))} />
      </Section>
      <Section title="建议措施">
        <ol>{analysis.recommendations.map((item) => <li key={item}>{item}</li>)}</ol>
      </Section>
      <Section title="验证问题">
        <ol>{analysis.verification_questions.map((item) => <li key={item}>{item}</li>)}</ol>
      </Section>
    </div>
  );
}
