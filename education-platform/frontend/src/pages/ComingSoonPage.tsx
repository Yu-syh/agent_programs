import { EmptyState, Icon } from "../components/ui";

export function ComingSoonPage({ kind }: { kind: "apps" | "developer" }) {
  const apps = kind === "apps";
  return (
    <div className="page-container">
      <div className="coming-hero">
        <span className="coming-icon">
          <Icon name={apps ? "spark" : "code"} size={34} />
        </span>
        <div>
          <span className="eyebrow">{apps ? "MODEL STUDIO" : "BUILD SPACE"}</span>
          <h1>{apps ? "大模型应用" : "大模型开发平台"}</h1>
          <p>
            {apps
              ? "面向课程与校园场景的模型应用正在接入统一身份和资源配额。"
              : "面向开发者的模型调试、工具编排与任务运行空间正在建设中。"}
          </p>
        </div>
      </div>
      <div className="panel">
        <EmptyState
          icon={apps ? "spark" : "code"}
          title="模块正在建设"
          description="本期已完成用户、课程与竞赛主链路，这两个入口将在后续版本接入模型服务。"
        />
      </div>
    </div>
  );
}
