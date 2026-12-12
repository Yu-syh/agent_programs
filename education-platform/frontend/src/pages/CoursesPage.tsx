import { useEffect, useMemo, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import {
  fileResponseBlob,
  get,
  post,
  put,
  request,
} from "../api";
import { useAuth } from "../auth";
import {
  Badge,
  EmptyState,
  errorMessage,
  formatBytes,
  formatDate,
  Icon,
  LoadingBlock,
  Modal,
} from "../components/ui";
import { useToast } from "../toast";
import type {
  Assignment,
  AssignmentSubmission,
  CourseDetail,
  CourseListItem,
  Material,
  User,
} from "../types";

type CourseTab = "content" | "assignments" | "members";

export function CoursesPage() {
  const { hasRole } = useAuth();
  const { showToast } = useToast();
  const [params, setParams] = useSearchParams();
  const selectedId = params.get("course");
  const [courses, setCourses] = useState<CourseListItem[]>([]);
  const [detail, setDetail] = useState<CourseDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [tab, setTab] = useState<CourseTab>("content");
  const [createOpen, setCreateOpen] = useState(false);
  const [chapterOpen, setChapterOpen] = useState(false);
  const [materialOpen, setMaterialOpen] = useState(false);
  const [assignmentOpen, setAssignmentOpen] = useState(false);
  const [memberOpen, setMemberOpen] = useState(false);
  const [video, setVideo] = useState<{ title: string; url: string; materialId: string } | null>(
    null,
  );
  const [submitTarget, setSubmitTarget] = useState<Assignment | null>(null);
  const [gradeTarget, setGradeTarget] = useState<{
    assignment: Assignment;
    submission: AssignmentSubmission;
  } | null>(null);
  const [courseForm, setCourseForm] = useState({
    code: "",
    title: "",
    term: "2026 秋季",
    description: "",
  });
  const [chapterForm, setChapterForm] = useState({ title: "", content: "" });
  const [materialForm, setMaterialForm] = useState({
    title: "",
    kind: "video",
    external_url: "",
    file: null as File | null,
  });
  const [assignmentForm, setAssignmentForm] = useState({
    title: "",
    description: "",
    due_at: "",
    max_score: 100,
  });
  const [students, setStudents] = useState<User[]>([]);
  const [selectedStudent, setSelectedStudent] = useState("");
  const [submitForm, setSubmitForm] = useState({
    content: "",
    file: null as File | null,
  });
  const [gradeForm, setGradeForm] = useState({ score: 0, feedback: "" });
  const [saving, setSaving] = useState(false);

  const loadCourses = async () => {
    try {
      setCourses(await get<CourseListItem[]>("/courses"));
    } catch (error) {
      showToast(errorMessage(error), "error");
    } finally {
      setLoading(false);
    }
  };

  const loadDetail = async (id: string) => {
    setDetailLoading(true);
    try {
      setDetail(await get<CourseDetail>(`/courses/${id}`));
    } catch (error) {
      showToast(errorMessage(error), "error");
      setParams({});
    } finally {
      setDetailLoading(false);
    }
  };

  useEffect(() => {
    void loadCourses();
  }, []);

  useEffect(() => {
    if (selectedId) void loadDetail(selectedId);
    else setDetail(null);
  }, [selectedId]);

  useEffect(() => {
    if (!video) return;
    return () => URL.revokeObjectURL(video.url);
  }, [video]);

  const openCourse = (id: string) => {
    setTab("content");
    setParams({ course: id });
  };

  const refresh = async () => {
    await loadCourses();
    if (selectedId) await loadDetail(selectedId);
  };

  const createCourse = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    try {
      const created = await post<CourseDetail>("/courses", courseForm);
      showToast("课程创建成功");
      setCreateOpen(false);
      setCourseForm({
        code: "",
        title: "",
        term: "2026 秋季",
        description: "",
      });
      await loadCourses();
      openCourse(created.id);
    } catch (error) {
      showToast(errorMessage(error), "error");
    } finally {
      setSaving(false);
    }
  };

  const addChapter = async (event: FormEvent) => {
    event.preventDefault();
    if (!selectedId) return;
    try {
      await post(`/courses/${selectedId}/chapters`, {
        ...chapterForm,
        position: detail?.chapters.length ?? 0,
      });
      showToast("章节已添加");
      setChapterOpen(false);
      setChapterForm({ title: "", content: "" });
      await refresh();
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const uploadMaterial = async (event: FormEvent) => {
    event.preventDefault();
    if (!selectedId) return;
    const form = new FormData();
    form.append("title", materialForm.title);
    form.append("kind", materialForm.kind);
    form.append("position", String(detail?.materials.length ?? 0));
    if (materialForm.external_url) {
      form.append("external_url", materialForm.external_url);
    }
    if (materialForm.file) form.append("file", materialForm.file);
    setSaving(true);
    try {
      await post(`/courses/${selectedId}/materials`, form);
      showToast("课程资料已上传");
      setMaterialOpen(false);
      setMaterialForm({ title: "", kind: "video", external_url: "", file: null });
      await refresh();
    } catch (error) {
      showToast(errorMessage(error), "error");
    } finally {
      setSaving(false);
    }
  };

  const addAssignment = async (event: FormEvent) => {
    event.preventDefault();
    if (!selectedId) return;
    try {
      await post(`/courses/${selectedId}/assignments`, {
        ...assignmentForm,
        max_score: Number(assignmentForm.max_score),
        due_at: assignmentForm.due_at
          ? new Date(assignmentForm.due_at).toISOString()
          : null,
      });
      showToast("课程任务已发布");
      setAssignmentOpen(false);
      setAssignmentForm({
        title: "",
        description: "",
        due_at: "",
        max_score: 100,
      });
      await refresh();
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const openMemberModal = async () => {
    try {
      const data = await get<User[]>("/students");
      const existing = new Set(detail?.members.map((entry) => entry.id));
      setStudents(data.filter((entry) => !existing.has(entry.id)));
      setSelectedStudent("");
      setMemberOpen(true);
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const addMember = async (event: FormEvent) => {
    event.preventDefault();
    if (!selectedId || !selectedStudent) return;
    try {
      await post(`/courses/${selectedId}/members`, { user_id: selectedStudent });
      showToast("学生已加入课程");
      setMemberOpen(false);
      await refresh();
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const openMaterial = async (material: Material) => {
    try {
      if (material.kind === "link" && material.external_url) {
        window.open(material.external_url, "_blank", "noopener,noreferrer");
        return;
      }
      const blob = await fileResponseBlob(`/materials/${material.id}/stream`);
      if (material.kind === "video") {
        setVideo({
          title: material.title,
          url: URL.createObjectURL(blob),
          materialId: material.id,
        });
      } else {
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = material.file_name ?? material.title;
        link.click();
        URL.revokeObjectURL(url);
      }
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const submitAssignment = async (event: FormEvent) => {
    event.preventDefault();
    if (!submitTarget) return;
    const form = new FormData();
    form.append("content", submitForm.content);
    if (submitForm.file) form.append("file", submitForm.file);
    try {
      await post(`/assignments/${submitTarget.id}/submissions`, form);
      showToast("任务已提交");
      setSubmitTarget(null);
      setSubmitForm({ content: "", file: null });
      await refresh();
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const gradeSubmission = async (event: FormEvent) => {
    event.preventDefault();
    if (!gradeTarget) return;
    try {
      await put(`/assignment-submissions/${gradeTarget.submission.id}/grade`, {
        score: Number(gradeForm.score),
        feedback: gradeForm.feedback,
      });
      showToast("批阅结果已保存");
      setGradeTarget(null);
      await refresh();
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const nextAssignment = useMemo(
    () =>
      detail?.assignments.find(
        (item) => !item.my_submission && (!item.due_at || new Date(item.due_at) > new Date()),
      ) ?? null,
    [detail],
  );

  if (loading) return <LoadingBlock label="正在读取课程空间" />;

  if (selectedId) {
    if (detailLoading || !detail) return <LoadingBlock label="正在打开课程" />;
    return (
      <div className="page-container course-detail-page">
        <button className="back-button" onClick={() => setParams({})}>
          <span>←</span> 返回课程列表
        </button>
        <section className="course-detail-hero">
          <div className="course-hero-icon">
            <Icon name="course" size={30} />
          </div>
          <div className="course-hero-copy">
            <div className="tag-row">
              <Badge tone="blue">{detail.code}</Badge>
              <Badge tone={detail.status === "active" ? "green" : "neutral"}>
                {detail.status === "active" ? "进行中" : detail.status}
              </Badge>
            </div>
            <h1>{detail.title}</h1>
            <p>{detail.description || "暂无课程简介"}</p>
            <div className="course-meta">
              <span><Icon name="user" size={15} /> {detail.teacher?.display_name}</span>
              <span><Icon name="group" size={15} /> {detail.student_count} 名学生</span>
              <span><Icon name="clock" size={15} /> {detail.term}</span>
            </div>
          </div>
          <div className="course-progress-ring">
            <strong>{detail.progress}%</strong>
            <span>学习进度</span>
          </div>
        </section>

        {detail.can_manage && (
          <div className="course-action-bar">
            <button className="button button-secondary" onClick={() => setChapterOpen(true)}>
              <Icon name="plus" size={16} /> 添加章节
            </button>
            <button className="button button-secondary" onClick={() => setMaterialOpen(true)}>
              <Icon name="upload" size={16} /> 上传资料
            </button>
            <button className="button button-primary" onClick={() => setAssignmentOpen(true)}>
              <Icon name="plus" size={16} /> 发布任务
            </button>
          </div>
        )}

        <div className="detail-tabs">
          <button className={tab === "content" ? "active" : ""} onClick={() => setTab("content")}>
            章节与资料 <span>{detail.materials.length}</span>
          </button>
          <button
            className={tab === "assignments" ? "active" : ""}
            onClick={() => setTab("assignments")}
          >
            课程任务 <span>{detail.assignments.length}</span>
          </button>
          <button className={tab === "members" ? "active" : ""} onClick={() => setTab("members")}>
            课程成员 <span>{detail.members.length}</span>
          </button>
        </div>

        {tab === "content" && (
          <div className="course-content-grid">
            <section className="panel chapter-panel">
              <div className="panel-heading">
                <div>
                  <span className="eyebrow">SYLLABUS</span>
                  <h2>课程章节</h2>
                </div>
              </div>
              {detail.chapters.length ? (
                <div className="chapter-list">
                  {detail.chapters.map((chapter, index) => (
                    <article key={chapter.id}>
                      <span className="chapter-index">{String(index + 1).padStart(2, "0")}</span>
                      <div>
                        <h3>{chapter.title}</h3>
                        <p>{chapter.content}</p>
                      </div>
                    </article>
                  ))}
                </div>
              ) : (
                <EmptyState title="尚未添加章节" description="教师可以从章节开始组织课程内容。" />
              )}
            </section>
            <section className="panel material-panel">
              <div className="panel-heading">
                <div>
                  <span className="eyebrow">RESOURCES</span>
                  <h2>学习资料</h2>
                </div>
              </div>
              {detail.materials.length ? (
                <div className="material-list">
                  {detail.materials.map((material) => (
                    <button key={material.id} onClick={() => void openMaterial(material)}>
                      <span className={`material-icon ${material.kind}`}>
                        <Icon
                          name={
                            material.kind === "video"
                              ? "video"
                              : material.kind === "link"
                                ? "link"
                                : "file"
                          }
                          size={20}
                        />
                      </span>
                      <span className="material-copy">
                        <strong>{material.title}</strong>
                        <small>
                          {material.kind === "video"
                            ? "教学视频"
                            : material.kind === "link"
                              ? "外部链接"
                              : material.file_name}
                          {material.size_bytes
                            ? ` · ${formatBytes(material.size_bytes)}`
                            : ""}
                        </small>
                      </span>
                      <span className="material-progress">
                        <span>
                          <i style={{ width: `${material.progress_percent}%` }} />
                        </span>
                        <small>{material.progress_percent}%</small>
                      </span>
                      <Icon name="chevron" size={17} />
                    </button>
                  ))}
                </div>
              ) : (
                <EmptyState
                  icon="video"
                  title="还没有学习资料"
                  description={
                    detail.can_manage
                      ? "上传教学视频、文档或外部链接。"
                      : "等待教师上传课程资料。"
                  }
                />
              )}
            </section>
          </div>
        )}

        {tab === "assignments" && (
          <div className="assignment-layout">
            {nextAssignment && (
              <section className="next-assignment">
                <div>
                  <span className="eyebrow">NEXT TASK</span>
                  <h2>{nextAssignment.title}</h2>
                  <p>{nextAssignment.description}</p>
                </div>
                <div>
                  <Badge tone="amber">截止 {formatDate(nextAssignment.due_at)}</Badge>
                  <button
                    className="button button-primary"
                    onClick={() => setSubmitTarget(nextAssignment)}
                  >
                    提交任务 <Icon name="arrow" size={16} />
                  </button>
                </div>
              </section>
            )}
            <section className="panel">
              <div className="panel-heading">
                <div>
                  <span className="eyebrow">ASSIGNMENTS</span>
                  <h2>任务列表</h2>
                </div>
              </div>
              {detail.assignments.length ? (
                <div className="assignment-list">
                  {detail.assignments.map((assignment) => (
                    <article key={assignment.id} className="assignment-card">
                      <div className="assignment-main">
                        <div className="assignment-title-row">
                          <h3>{assignment.title}</h3>
                          {assignment.my_submission ? (
                            <Badge
                              tone={assignment.my_submission.status === "graded" ? "green" : "blue"}
                            >
                              {assignment.my_submission.status === "graded" ? "已批阅" : "已提交"}
                            </Badge>
                          ) : (
                            <Badge tone="neutral">待提交</Badge>
                          )}
                        </div>
                        <p>{assignment.description}</p>
                        <small>
                          截止 {formatDate(assignment.due_at)} · 满分 {assignment.max_score}
                        </small>
                        {assignment.my_submission?.status === "graded" && (
                          <div className="grade-result">
                            <strong>{assignment.my_submission.score}</strong>
                            <span>分</span>
                            <p>{assignment.my_submission.feedback || "教师暂未填写评语"}</p>
                          </div>
                        )}
                      </div>
                      {!detail.can_manage && !assignment.my_submission?.status && (
                        <button
                          className="small-button"
                          onClick={() => setSubmitTarget(assignment)}
                        >
                          提交
                        </button>
                      )}
                      {detail.can_manage && (
                        <div className="submission-inbox">
                          <strong>{assignment.submissions?.length ?? 0} 份提交</strong>
                          {assignment.submissions?.map((submission) => (
                            <div key={submission.id}>
                              <span>
                                {submission.student_name}
                                <small>
                                  {submission.status === "graded"
                                    ? `${submission.score} 分`
                                    : "待批阅"}
                                </small>
                              </span>
                              <button
                                className="small-button"
                                onClick={() => {
                                  setGradeTarget({ assignment, submission });
                                  setGradeForm({
                                    score: submission.score ?? 0,
                                    feedback: submission.feedback ?? "",
                                  });
                                }}
                              >
                                {submission.status === "graded" ? "改评" : "批阅"}
                              </button>
                            </div>
                          ))}
                        </div>
                      )}
                    </article>
                  ))}
                </div>
              ) : (
                <EmptyState
                  title="暂无课程任务"
                  description={detail.can_manage ? "发布任务后，学生可在线提交。" : "等待教师发布任务。"}
                />
              )}
            </section>
          </div>
        )}

        {tab === "members" && (
          <section className="panel">
            <div className="table-toolbar">
              <div>
                <h2>课程成员</h2>
                <p>{detail.student_count} 名学生 · {detail.members.length - 1} 名教师</p>
              </div>
              {detail.can_manage && (
                <button className="button button-primary" onClick={() => void openMemberModal()}>
                  <Icon name="plus" size={16} /> 添加学生
                </button>
              )}
            </div>
            <div className="member-grid">
              {detail.members.map((member) => (
                <article key={member.id}>
                  <span className="avatar">{member.display_name.slice(0, 1)}</span>
                  <div>
                    <strong>{member.display_name}</strong>
                    <small>@{member.username} · {member.member_role === "teacher" ? "授课教师" : "学生"}</small>
                  </div>
                  <Badge tone={member.member_role === "teacher" ? "violet" : "blue"}>
                    {member.member_role === "teacher" ? "教师" : "学生"}
                  </Badge>
                </article>
              ))}
            </div>
          </section>
        )}

        <Modal open={Boolean(video)} title={video?.title ?? "视频播放"} onClose={() => setVideo(null)} width="880px">
          {video && (
            <video
              className="video-player"
              src={video.url}
              controls
              autoPlay
              onEnded={async () => {
                try {
                  await request(`/materials/${video.materialId}/progress?percent=100`, {
                    method: "PUT",
                  });
                  await loadDetail(detail.id);
                } catch {
                  // Playback should not fail if progress persistence is unavailable.
                }
              }}
            />
          )}
        </Modal>

        <Modal open={Boolean(submitTarget)} title="提交课程任务" onClose={() => setSubmitTarget(null)}>
          <form className="stack-form" onSubmit={submitAssignment}>
            <label>
              说明 / 答案
              <textarea
                rows={6}
                value={submitForm.content}
                onChange={(event) => setSubmitForm({ ...submitForm, content: event.target.value })}
                placeholder="输入方案说明或代码仓库地址…"
              />
            </label>
            <label className="file-drop">
              <Icon name="upload" size={22} />
              <span>{submitForm.file ? submitForm.file.name : "选择附件（可选）"}</span>
              <input
                type="file"
                onChange={(event) =>
                  setSubmitForm({ ...submitForm, file: event.target.files?.[0] ?? null })
                }
              />
            </label>
            <div className="form-actions">
              <button type="button" className="button button-secondary" onClick={() => setSubmitTarget(null)}>
                取消
              </button>
              <button className="button button-primary">确认提交</button>
            </div>
          </form>
        </Modal>

        <Modal
          open={Boolean(gradeTarget)}
          title={`批阅 · ${gradeTarget?.submission.student_name ?? ""}`}
          onClose={() => setGradeTarget(null)}
        >
          <form className="stack-form" onSubmit={gradeSubmission}>
            <div className="submission-preview">
              <strong>学生提交内容</strong>
              <p>{gradeTarget?.submission.content || "学生未填写文字内容。"}</p>
              {gradeTarget?.submission.file_name && (
                <button
                  type="button"
                  className="attachment-link"
                  onClick={async () => {
                    try {
                      const blob = await fileResponseBlob(
                        `/assignment-submissions/${gradeTarget.submission.id}/file`,
                      );
                      const url = URL.createObjectURL(blob);
                      const link = document.createElement("a");
                      link.href = url;
                      link.download =
                        gradeTarget.submission.file_name ?? "assignment-file";
                      link.click();
                      URL.revokeObjectURL(url);
                    } catch (error) {
                      showToast(errorMessage(error), "error");
                    }
                  }}
                >
                  <Icon name="file" size={16} />
                  {gradeTarget.submission.file_name}
                  <Icon name="download" size={14} />
                </button>
              )}
            </div>
            <label>
              分数（满分 {gradeTarget?.assignment.max_score}）
              <input
                type="number"
                min="0"
                max={gradeTarget?.assignment.max_score}
                value={gradeForm.score}
                onChange={(event) => setGradeForm({ ...gradeForm, score: Number(event.target.value) })}
                required
              />
            </label>
            <label>
              评语
              <textarea
                rows={4}
                value={gradeForm.feedback}
                onChange={(event) => setGradeForm({ ...gradeForm, feedback: event.target.value })}
              />
            </label>
            <div className="form-actions">
              <button type="button" className="button button-secondary" onClick={() => setGradeTarget(null)}>
                取消
              </button>
              <button className="button button-primary">保存批阅</button>
            </div>
          </form>
        </Modal>

        <Modal open={chapterOpen} title="添加课程章节" onClose={() => setChapterOpen(false)}>
          <form className="stack-form" onSubmit={addChapter}>
            <label>
              章节标题
              <input
                required
                value={chapterForm.title}
                onChange={(event) => setChapterForm({ ...chapterForm, title: event.target.value })}
              />
            </label>
            <label>
              章节说明
              <textarea
                rows={4}
                value={chapterForm.content}
                onChange={(event) => setChapterForm({ ...chapterForm, content: event.target.value })}
              />
            </label>
            <div className="form-actions">
              <button type="button" className="button button-secondary" onClick={() => setChapterOpen(false)}>取消</button>
              <button className="button button-primary">添加章节</button>
            </div>
          </form>
        </Modal>

        <Modal open={materialOpen} title="上传课程资料" onClose={() => setMaterialOpen(false)}>
          <form className="stack-form" onSubmit={uploadMaterial}>
            <label>
              资料标题
              <input
                required
                value={materialForm.title}
                onChange={(event) => setMaterialForm({ ...materialForm, title: event.target.value })}
              />
            </label>
            <label>
              资料类型
              <select
                value={materialForm.kind}
                onChange={(event) => setMaterialForm({ ...materialForm, kind: event.target.value })}
              >
                <option value="video">教学视频</option>
                <option value="document">文档资料</option>
                <option value="link">外部链接</option>
              </select>
            </label>
            {materialForm.kind === "link" ? (
              <label>
                链接地址
                <input
                  type="url"
                  required
                  value={materialForm.external_url}
                  onChange={(event) => setMaterialForm({ ...materialForm, external_url: event.target.value })}
                />
              </label>
            ) : (
              <label className="file-drop">
                <Icon name="upload" size={22} />
                <span>{materialForm.file ? materialForm.file.name : "选择本地文件，最大 300 MB"}</span>
                <input
                  required
                  type="file"
                  accept={materialForm.kind === "video" ? "video/*" : undefined}
                  onChange={(event) =>
                    setMaterialForm({ ...materialForm, file: event.target.files?.[0] ?? null })
                  }
                />
              </label>
            )}
            <div className="form-actions">
              <button type="button" className="button button-secondary" onClick={() => setMaterialOpen(false)}>取消</button>
              <button className="button button-primary" disabled={saving}>
                {saving ? "上传中…" : "上传资料"}
              </button>
            </div>
          </form>
        </Modal>

        <Modal open={assignmentOpen} title="发布课程任务" onClose={() => setAssignmentOpen(false)}>
          <form className="stack-form" onSubmit={addAssignment}>
            <label>
              任务标题
              <input
                required
                value={assignmentForm.title}
                onChange={(event) => setAssignmentForm({ ...assignmentForm, title: event.target.value })}
              />
            </label>
            <label>
              任务说明
              <textarea
                rows={5}
                value={assignmentForm.description}
                onChange={(event) => setAssignmentForm({ ...assignmentForm, description: event.target.value })}
              />
            </label>
            <div className="two-column-fields">
              <label>
                截止时间
                <input
                  type="datetime-local"
                  value={assignmentForm.due_at}
                  onChange={(event) => setAssignmentForm({ ...assignmentForm, due_at: event.target.value })}
                />
              </label>
              <label>
                满分
                <input
                  type="number"
                  min="1"
                  value={assignmentForm.max_score}
                  onChange={(event) => setAssignmentForm({ ...assignmentForm, max_score: Number(event.target.value) })}
                />
              </label>
            </div>
            <div className="form-actions">
              <button type="button" className="button button-secondary" onClick={() => setAssignmentOpen(false)}>取消</button>
              <button className="button button-primary">发布任务</button>
            </div>
          </form>
        </Modal>

        <Modal open={memberOpen} title="添加课程学生" onClose={() => setMemberOpen(false)}>
          <form className="stack-form" onSubmit={addMember}>
            <label>
              选择学生
              <select
                required
                value={selectedStudent}
                onChange={(event) => setSelectedStudent(event.target.value)}
              >
                <option value="">请选择</option>
                {students.map((student) => (
                  <option key={student.id} value={student.id}>
                    {student.display_name} · @{student.username}
                  </option>
                ))}
              </select>
            </label>
            <div className="form-actions">
              <button type="button" className="button button-secondary" onClick={() => setMemberOpen(false)}>取消</button>
              <button className="button button-primary">加入课程</button>
            </div>
          </form>
        </Modal>
      </div>
    );
  }

  return (
    <div className="page-container courses-page">
      <section className="page-title-row">
        <div>
          <span className="eyebrow">CLASSROOM</span>
          <h1>课堂平台</h1>
          <p>组织课程内容、追踪学习进度，并完成教学任务闭环。</p>
        </div>
        {hasRole("teacher", "platform_admin") && (
          <button className="button button-primary" onClick={() => setCreateOpen(true)}>
            <Icon name="plus" size={17} /> 创建课程
          </button>
        )}
      </section>

      {courses.length ? (
        <section className="course-card-grid">
          {courses.map((course, index) => (
            <button
              key={course.id}
              className={`course-card course-accent-${index % 4}`}
              onClick={() => openCourse(course.id)}
            >
              <div className="course-card-top">
                <span className="course-monogram large">{course.title.slice(0, 1)}</span>
                <Badge tone={course.status === "active" ? "green" : "neutral"}>
                  {course.status === "active" ? "进行中" : "草稿"}
                </Badge>
              </div>
              <span className="course-code">{course.code} · {course.term}</span>
              <h2>{course.title}</h2>
              <p>{course.description}</p>
              <div className="course-card-meta">
                <span><Icon name="user" size={15} /> {course.teacher?.display_name}</span>
                <span><Icon name="group" size={15} /> {course.student_count} 人</span>
                <span><Icon name="file" size={15} /> {course.material_count} 项</span>
              </div>
              <div className="course-card-progress">
                <span><i style={{ width: `${course.progress}%` }} /></span>
                <small>{course.progress}% 已完成</small>
              </div>
            </button>
          ))}
        </section>
      ) : (
        <div className="panel">
          <EmptyState
            icon="course"
            title="暂无课程"
            description="教师创建课程后，课程会显示在这里。"
          />
        </div>
      )}

      <Modal open={createOpen} title="创建课程" onClose={() => setCreateOpen(false)}>
        <form className="grid-form" onSubmit={createCourse}>
          <label>
            课程编码
            <input
              required
              placeholder="如 AI-2027"
              value={courseForm.code}
              onChange={(event) => setCourseForm({ ...courseForm, code: event.target.value })}
            />
          </label>
          <label>
            开课学期
            <input
              required
              value={courseForm.term}
              onChange={(event) => setCourseForm({ ...courseForm, term: event.target.value })}
            />
          </label>
          <label className="span-2">
            课程名称
            <input
              required
              value={courseForm.title}
              onChange={(event) => setCourseForm({ ...courseForm, title: event.target.value })}
            />
          </label>
          <label className="span-2">
            课程简介
            <textarea
              rows={4}
              value={courseForm.description}
              onChange={(event) => setCourseForm({ ...courseForm, description: event.target.value })}
            />
          </label>
          <div className="form-actions span-2">
            <button type="button" className="button button-secondary" onClick={() => setCreateOpen(false)}>取消</button>
            <button className="button button-primary" disabled={saving}>
              {saving ? "创建中…" : "创建课程"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
