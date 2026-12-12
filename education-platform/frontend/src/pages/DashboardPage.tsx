import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { get } from "../api";
import { useAuth } from "../auth";
import {
  Badge,
  formatDate,
  Icon,
  LoadingBlock,
  type IconName,
} from "../components/ui";
import type {
  Competition,
  CourseListItem,
  Dashboard,
} from "../types";

export function DashboardPage() {
  const { user, hasRole } = useAuth();
  const navigate = useNavigate();
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [courses, setCourses] = useState<CourseListItem[]>([]);
  const [competitions, setCompetitions] = useState<Competition[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const load = async () => {
      try {
        const [courseData, competitionData] = await Promise.all([
          get<CourseListItem[]>("/courses"),
          get<Competition[]>("/competitions"),
        ]);
        setCourses(courseData);
        setCompetitions(competitionData);
        if (hasRole("platform_admin")) {
          setDashboard(await get<Dashboard>("/admin/dashboard"));
        }
      } finally {
        setLoading(false);
      }
    };
    void load();
  }, []);

  if (loading) return <LoadingBlock label="正在汇总工作台数据" />;
  const isStudent = hasRole("student");
  const isAdvisor = hasRole("competition_advisor");
  const pending = competitions.filter((item) => item.status === "registration");

  return (
    <div className="page-container dashboard-page">
      <section className="welcome-band">
        <div>
          <span className="eyebrow">TODAY AT ZHIXUE</span>
          <h1>你好，{user?.display_name}</h1>
          <p>
            {isStudent
              ? "继续课程学习，或关注你正在参与的竞赛。"
              : isAdvisor
                ? "课程资源与关联队伍已汇总在这里。"
                : "平台运行状态与关键业务数据已更新。"}
          </p>
        </div>
        <div className="date-chip">
          <Icon name="clock" size={18} />
          {new Intl.DateTimeFormat("zh-CN", {
            month: "long",
            day: "numeric",
            weekday: "long",
          }).format(new Date())}
        </div>
      </section>

      <section className="quick-stats">
        <StatCard
          icon="course"
          label={hasRole("teacher", "platform_admin") ? "我的课程" : "在学课程"}
          value={courses.length}
          detail={`${courses.reduce((sum, item) => sum + item.material_count, 0)} 项课程资料`}
          tone="blue"
        />
        <StatCard
          icon="trophy"
          label="开放赛事"
          value={pending.length}
          detail={`${competitions.reduce((sum, item) => sum + item.team_count, 0)} 支队伍参与`}
          tone="violet"
        />
        <StatCard
          icon="activity"
          label="学习进度"
          value={`${courses.length ? Math.round(courses.reduce((sum, item) => sum + item.progress, 0) / courses.length) : 0}%`}
          detail="按已开放资料计算"
          tone="green"
        />
        {dashboard ? (
          <StatCard
            icon="users"
            label="平台账号"
            value={dashboard.users.total}
            detail={`${dashboard.users.online} 人在线`}
            tone="amber"
          />
        ) : (
          <StatCard
            icon="shield"
            label="当前身份"
            value={user?.roles[0]?.label ?? "用户"}
            detail="统一账号权限已生效"
            tone="amber"
          />
        )}
      </section>

      <div className="dashboard-grid">
        <section className="panel span-2">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">LEARNING</span>
              <h2>最近课程</h2>
            </div>
            <button className="text-button" onClick={() => navigate("/app/courses")}>
              全部课程 <Icon name="arrow" size={16} />
            </button>
          </div>
          {courses.length ? (
            <div className="compact-course-list">
              {courses.slice(0, 3).map((course) => (
                <button
                  key={course.id}
                  className="compact-course"
                  onClick={() => navigate(`/app/courses?course=${course.id}`)}
                >
                  <span className="course-monogram">
                    {course.title.slice(0, 1)}
                  </span>
                  <span className="compact-course-main">
                    <strong>{course.title}</strong>
                    <small>
                      {course.term} · {course.teacher?.display_name}
                    </small>
                  </span>
                  <span className="progress-line">
                    <span style={{ width: `${course.progress}%` }} />
                  </span>
                  <span className="progress-value">{course.progress}%</span>
                  <Icon name="chevron" size={17} />
                </button>
              ))}
            </div>
          ) : (
            <p className="muted">暂无课程，等待教师创建或加入课程。</p>
          )}
        </section>

        <section className="panel">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">EVENTS</span>
              <h2>竞赛动态</h2>
            </div>
          </div>
          <div className="event-list">
            {competitions.slice(0, 3).map((competition) => (
              <button
                key={competition.id}
                className="event-item"
                onClick={() => navigate(`/app/competitions?event=${competition.id}`)}
              >
                <span className="event-date">
                  <strong>{competition.title.slice(0, 1)}</strong>
                  <small>{competition.tracks.length} 个赛道</small>
                </span>
                <span className="event-copy">
                  <strong>{competition.title}</strong>
                  <small>
                    报名截止 {formatDate(competition.registration_end)}
                  </small>
                </span>
                <Badge tone={competition.status === "registration" ? "green" : "blue"}>
                  {competition.status === "registration" ? "报名中" : "进行中"}
                </Badge>
              </button>
            ))}
          </div>
        </section>
      </div>

      {dashboard && (
        <section className="panel service-strip">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">SYSTEM</span>
              <h2>服务状态</h2>
            </div>
            <button className="text-button" onClick={() => navigate("/app/admin")}>
              管理后台 <Icon name="arrow" size={16} />
            </button>
          </div>
          <div className="service-items">
            {dashboard.services.map((service) => (
              <div key={service.name}>
                <span className="status-dot" />
                <span>
                  <strong>{service.name}</strong>
                  <small>{service.detail}</small>
                </span>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

function StatCard({
  icon,
  label,
  value,
  detail,
  tone,
}: {
  icon: IconName;
  label: string;
  value: string | number;
  detail: string;
  tone: string;
}) {
  return (
    <article className={`stat-card stat-${tone}`}>
      <span className="stat-icon">
        <Icon name={icon} size={22} />
      </span>
      <div>
        <span>{label}</span>
        <strong>{value}</strong>
        <small>{detail}</small>
      </div>
    </article>
  );
}
