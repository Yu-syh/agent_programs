import { useEffect, useMemo, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import {
  del,
  fileResponseBlob,
  get,
  patch,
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
  Competition,
  CompetitionResults,
  Team,
  TeamScoreResult,
  User,
} from "../types";

const statusLabels: Record<
  Competition["status"],
  { label: string; tone: "neutral" | "blue" | "green" | "amber" | "violet" | "red" }
> = {
  draft: { label: "草稿", tone: "neutral" },
  registration: { label: "报名中", tone: "green" },
  running: { label: "进行中", tone: "blue" },
  reviewing: { label: "评审中", tone: "violet" },
  published: { label: "已发布", tone: "amber" },
  ended: { label: "已结束", tone: "neutral" },
};

const teamStatusLabels: Record<
  Team["status"],
  { label: string; tone: "neutral" | "blue" | "green" | "amber" | "red" }
> = {
  pending_school_review: { label: "待校审", tone: "amber" },
  approved: { label: "已通过校审", tone: "green" },
  rejected: { label: "已退回", tone: "red" },
  withdrawn: { label: "已撤回", tone: "neutral" },
};

export function CompetitionsPage() {
  const { user, hasRole } = useAuth();
  const { showToast } = useToast();
  const [params, setParams] = useSearchParams();
  const selectedId = params.get("event");
  const isPlatform = hasRole("platform_admin");
  const isSchoolAdmin = hasRole("school_admin");
  const isExpert = hasRole("expert");
  const [competitions, setCompetitions] = useState<Competition[]>([]);
  const [detail, setDetail] = useState<Competition | null>(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [trackOpen, setTrackOpen] = useState(false);
  const [teamOpen, setTeamOpen] = useState(false);
  const [memberTeam, setMemberTeam] = useState<Team | null>(null);
  const [submissionTeam, setSubmissionTeam] = useState<Team | null>(null);
  const [scoreTeam, setScoreTeam] = useState<Team | null>(null);
  const [assignmentTeam, setAssignmentTeam] = useState<Team | null>(null);
  const [advisorTeam, setAdvisorTeam] = useState<Team | null>(null);
  const [resultTeam, setResultTeam] = useState<Team | null>(null);
  const [results, setResults] = useState<TeamScoreResult | null>(null);
  const [students, setStudents] = useState<User[]>([]);
  const [experts, setExperts] = useState<User[]>([]);
  const [advisors, setAdvisors] = useState<User[]>([]);
  const [saving, setSaving] = useState(false);
  const [competitionForm, setCompetitionForm] = useState({
    title: "",
    description: "",
    status: "registration",
    registration_start: "2026-12-01T09:00",
    registration_end: "2026-12-31T23:59",
    submission_start: "2026-12-12T00:00",
    submission_end: "2027-02-20T23:59",
  });
  const [trackForm, setTrackForm] = useState({
    name: "",
    stage: "preliminary",
    submission_kind: "zip",
    min_members: 1,
    max_members: 5,
    description: "",
  });
  const [teamForm, setTeamForm] = useState({
    name: "",
    track_id: "",
    member_ids: [] as string[],
  });
  const [selectedMember, setSelectedMember] = useState("");
  const [submissionForm, setSubmissionForm] = useState({
    content: "",
    file: null as File | null,
  });
  const [scoreForm, setScoreForm] = useState({ score: 85, comment: "" });
  const [selectedExpert, setSelectedExpert] = useState("");
  const [selectedAdvisor, setSelectedAdvisor] = useState("");
  const [advisorRole, setAdvisorRole] = useState("first");
  const [promoteTrack, setPromoteTrack] = useState("");
  const [rankingOpen, setRankingOpen] = useState(false);
  const [rankings, setRankings] = useState<CompetitionResults | null>(null);

  const changeCompetitionStatus = async (status: Competition["status"]) => {
    if (!detail) return;
    try {
      await patch(`/competitions/${detail.id}`, { status });
      showToast("赛事状态已更新");
      await refresh();
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const openRankings = async () => {
    if (!detail) return;
    try {
      setRankings(await get<CompetitionResults>(`/competitions/${detail.id}/results`));
      setRankingOpen(true);
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const loadCompetitions = async () => {
    try {
      setCompetitions(await get<Competition[]>("/competitions"));
    } catch (error) {
      showToast(errorMessage(error), "error");
    } finally {
      setLoading(false);
    }
  };

  const loadDetail = async (id: string) => {
    setDetailLoading(true);
    try {
      setDetail(await get<Competition>(`/competitions/${id}`));
    } catch (error) {
      showToast(errorMessage(error), "error");
      setParams({});
    } finally {
      setDetailLoading(false);
    }
  };

  useEffect(() => {
    void loadCompetitions();
  }, []);

  useEffect(() => {
    if (selectedId) void loadDetail(selectedId);
    else setDetail(null);
  }, [selectedId]);

  const refresh = async () => {
    await loadCompetitions();
    if (selectedId) await loadDetail(selectedId);
  };

  const loadStudents = async () => {
    try {
      setStudents(await get<User[]>("/students"));
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const createCompetition = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    try {
      const created = await post<Competition>("/competitions", {
        ...competitionForm,
        registration_start: new Date(competitionForm.registration_start).toISOString(),
        registration_end: new Date(competitionForm.registration_end).toISOString(),
        submission_start: new Date(competitionForm.submission_start).toISOString(),
        submission_end: new Date(competitionForm.submission_end).toISOString(),
      });
      showToast("赛事创建成功，请继续配置赛道");
      setCreateOpen(false);
      await loadCompetitions();
      setParams({ event: created.id });
    } catch (error) {
      showToast(errorMessage(error), "error");
    } finally {
      setSaving(false);
    }
  };

  const createTrack = async (event: FormEvent) => {
    event.preventDefault();
    if (!detail) return;
    try {
      await post(`/competitions/${detail.id}/tracks`, {
        ...trackForm,
        min_members: Number(trackForm.min_members),
        max_members: Number(trackForm.max_members),
      });
      showToast("赛道已添加");
      setTrackOpen(false);
      setTrackForm({
        name: "",
        stage: "preliminary",
        submission_kind: "zip",
        min_members: 1,
        max_members: 5,
        description: "",
      });
      await refresh();
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const openTeamModal = async () => {
    if (!detail) return;
    const preliminary = detail.tracks.find((track) => track.stage === "preliminary");
    setTeamForm({
      name: "",
      track_id: preliminary?.id ?? "",
      member_ids: [],
    });
    if (!hasRole("student")) await loadStudents();
    setTeamOpen(true);
  };

  const createTeam = async (event: FormEvent) => {
    event.preventDefault();
    if (!detail) return;
    try {
      await post(`/competitions/${detail.id}/teams`, teamForm);
      showToast("队伍已创建，等待本校审核");
      setTeamOpen(false);
      await refresh();
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const openMembers = async (team: Team) => {
    try {
      const data = await get<User[]>("/students");
      const existing = new Set(team.members.map((member) => member.id));
      setStudents(data.filter((entry) => !existing.has(entry.id)));
      setSelectedMember("");
      setMemberTeam(team);
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const addMember = async (event: FormEvent) => {
    event.preventDefault();
    if (!memberTeam || !selectedMember) return;
    try {
      await post(`/teams/${memberTeam.id}/members`, { user_id: selectedMember });
      showToast("成员已加入队伍");
      setMemberTeam(null);
      await refresh();
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const removeMember = async (team: Team, memberId: string) => {
    try {
      await del(`/teams/${team.id}/members/${memberId}`);
      showToast("成员已移出队伍");
      await refresh();
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const review = async (team: Team, approved: boolean) => {
    const comment = window.prompt(
      approved ? "填写审核通过说明（可选）" : "请填写退回原因",
      approved ? "材料符合本校参赛要求" : "",
    );
    if (comment === null) return;
    try {
      await post(`/teams/${team.id}/review`, {
        status: approved ? "approved" : "rejected",
        comment,
      });
      showToast(approved ? "队伍已通过校审" : "队伍已退回");
      await refresh();
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const submitWork = async (event: FormEvent) => {
    event.preventDefault();
    if (!submissionTeam) return;
    const form = new FormData();
    form.append("content", submissionForm.content);
    form.append("finalize", "true");
    if (submissionForm.file) form.append("file", submissionForm.file);
    setSaving(true);
    try {
      await post(`/teams/${submissionTeam.id}/submissions`, form);
      showToast("作品已正式提交并冻结");
      setSubmissionTeam(null);
      setSubmissionForm({ content: "", file: null });
      await refresh();
    } catch (error) {
      showToast(errorMessage(error), "error");
    } finally {
      setSaving(false);
    }
  };

  const downloadSubmission = async (team: Team) => {
    if (!team.submission) return;
    try {
      const blob = await fileResponseBlob(`/submissions/${team.submission.id}/download`);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = team.submission.file_name ?? `${team.name}-作品`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const openAssignment = async (team: Team) => {
    try {
      setExperts(await get<User[]>("/experts"));
      setSelectedExpert("");
      setAssignmentTeam(team);
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const assignExpert = async (event: FormEvent) => {
    event.preventDefault();
    if (!detail || !assignmentTeam || !selectedExpert) return;
    try {
      await post(`/competitions/${detail.id}/assignments`, {
        team_id: assignmentTeam.id,
        expert_id: selectedExpert,
      });
      showToast("专家已指派");
      setAssignmentTeam(null);
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const saveScore = async (event: FormEvent) => {
    event.preventDefault();
    if (!scoreTeam) return;
    try {
      await put(`/teams/${scoreTeam.id}/scores`, {
        score: Number(scoreForm.score),
        comment: scoreForm.comment,
      });
      showToast("评分已保存");
      setScoreTeam(null);
      await refresh();
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const openResults = async (team: Team) => {
    try {
      setResults(await get<TeamScoreResult>(`/teams/${team.id}/scores`));
      setResultTeam(team);
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const openAdvisor = async (team: Team) => {
    try {
      setAdvisors(await get<User[]>("/advisors"));
      setSelectedAdvisor("");
      setAdvisorRole("first");
      setAdvisorTeam(team);
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const saveAdvisor = async (event: FormEvent) => {
    event.preventDefault();
    if (!advisorTeam || !selectedAdvisor) return;
    try {
      await post(`/teams/${advisorTeam.id}/advisors`, {
        user_id: selectedAdvisor,
        role: advisorRole,
      });
      showToast("竞赛指导老师已设置");
      setAdvisorTeam(null);
      await refresh();
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const promote = async (team: Team) => {
    const finalTracks = detail?.tracks.filter((track) => track.stage === "final") ?? [];
    if (!finalTracks.length) {
      showToast("请先配置决赛赛道", "error");
      return;
    }
    const target = promoteTrack || finalTracks[0].id;
    if (!window.confirm(`确认将「${team.name}」晋级到决赛赛道？`)) return;
    try {
      await post(`/teams/${team.id}/promote`, { to_track_id: target });
      showToast("队伍晋级成功");
      await refresh();
    } catch (error) {
      showToast(errorMessage(error), "error");
    }
  };

  const preliminaryTracks = useMemo(
    () => detail?.tracks.filter((track) => track.stage === "preliminary") ?? [],
    [detail],
  );

  if (loading) return <LoadingBlock label="正在读取竞赛信息" />;

  if (selectedId) {
    if (detailLoading || !detail) return <LoadingBlock label="正在打开赛事空间" />;
    const finalTracks = detail.tracks.filter((track) => track.stage === "final");
    return (
      <div className="page-container competition-detail-page">
        <button className="back-button" onClick={() => setParams({})}>
          <span>←</span> 返回赛事列表
        </button>
        <section className="competition-detail-hero">
          <div>
            <div className="tag-row">
              <Badge tone={statusLabels[detail.status].tone}>
                {statusLabels[detail.status].label}
              </Badge>
              <span className="competition-id">ID · {detail.id.slice(-8).toUpperCase()}</span>
            </div>
            <h1>{detail.title}</h1>
            <p>{detail.description}</p>
            <div className="competition-date-line">
              <span><Icon name="clock" size={16} /> 报名 {formatDate(detail.registration_start)} 至 {formatDate(detail.registration_end)}</span>
              <span><Icon name="upload" size={16} /> 提交截止 {formatDate(detail.submission_end)}</span>
            </div>
          </div>
          <div className="competition-hero-stats">
            <div><strong>{detail.approved_team_count}</strong><span>已通过队伍</span></div>
            <div><strong>{detail.tracks.length}</strong><span>赛道</span></div>
            <div><strong>{detail.teams?.reduce((sum, team) => sum + (team.score_count || 0), 0) ?? 0}</strong><span>专家评分</span></div>
          </div>
        </section>

        <div className="competition-toolbar">
          <div className="detail-tabs">
            <button className="active">赛事工作区</button>
          </div>
          <div className="toolbar-actions">
            {(isPlatform || detail.status === "published") && (
              <button className="button button-secondary" onClick={() => void openRankings()}>
                <Icon name="medal" size={16} /> 查看赛事排名
              </button>
            )}
            {isPlatform && (
              <select
                className="status-select"
                value={detail.status}
                onChange={(event) =>
                  void changeCompetitionStatus(
                    event.target.value as Competition["status"],
                  )
                }
              >
                <option value="draft">草稿</option>
                <option value="registration">开放报名</option>
                <option value="running">比赛进行中</option>
                <option value="reviewing">评审中</option>
                <option value="published">发布成绩</option>
                <option value="ended">结束赛事</option>
              </select>
            )}
            {isPlatform && (
              <button className="button button-secondary" onClick={() => setTrackOpen(true)}>
                <Icon name="plus" size={16} /> 添加赛道
              </button>
            )}
            {hasRole("student", "competition_advisor", "platform_admin", "school_admin") &&
              detail.status === "registration" && (
                <button className="button button-primary" onClick={() => void openTeamModal()}>
                  <Icon name="plus" size={16} />
                  {hasRole("student") ? "创建我的队伍" : "代建队伍"}
                </button>
              )}
          </div>
        </div>

        <section className="track-strip">
          {detail.tracks.map((track) => (
            <article key={track.id}>
              <span className="track-stage">{track.stage === "final" ? "FINAL" : "PRELIMINARY"}</span>
              <h3>{track.name}</h3>
              <p>{track.description}</p>
              <div>
                <Badge tone={track.submission_kind === "zip" ? "blue" : "violet"}>
                  {track.submission_kind === "zip" ? "ZIP 作品" : "分题答案"}
                </Badge>
                <small>{track.min_members}–{track.max_members} 人</small>
              </div>
            </article>
          ))}
        </section>

        <section className="panel teams-panel">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">TEAMS</span>
              <h2>参赛队伍</h2>
            </div>
            <Badge tone="blue">{detail.teams?.length ?? 0} 支可见</Badge>
          </div>

          {detail.teams?.length ? (
            <div className="team-list">
              {detail.teams.map((team) => {
                const currentMember = team.members.find((member) => member.id === user?.id);
                const isCaptain = currentMember?.role === "captain";
                const isAdvisor = team.advisors.some((advisor) => advisor.id === user?.id);
                const canManage =
                  isPlatform ||
                  isCaptain ||
                  isAdvisor ||
                  (isSchoolAdmin && user?.school_id === team.school_id);
                const canSubmit =
                  team.status === "approved" &&
                  Boolean(currentMember) &&
                  (team.submission_kind === "questions" || isCaptain) &&
                  (!team.submission || team.submission.status !== "submitted");
                return (
                  <article key={team.id} className="team-card">
                    <div className="team-card-head">
                      <div className="team-identity">
                        <span className="team-mark"><Icon name="group" size={22} /></span>
                        <div>
                          <h3>{team.name}</h3>
                          <p>{team.school_name} · {team.track_name}</p>
                        </div>
                      </div>
                      <Badge tone={teamStatusLabels[team.status].tone}>
                        {teamStatusLabels[team.status].label}
                      </Badge>
                    </div>
                    {team.review_comment && (
                      <p className="review-comment">校审意见：{team.review_comment}</p>
                    )}
                    <div className="team-people">
                      <div>
                        <strong>队员</strong>
                        <div className="person-chips">
                          {team.members.map((member) => (
                            <span key={member.id} className={member.role === "captain" ? "captain" : ""}>
                              {member.display_name}
                              {member.role === "captain" && <small>队长</small>}
                              {canManage && member.role !== "captain" && team.status === "pending_school_review" && (
                                <button
                                  aria-label={`移除${member.display_name}`}
                                  onClick={() => void removeMember(team, member.id)}
                                >
                                  ×
                                </button>
                              )}
                            </span>
                          ))}
                        </div>
                      </div>
                      <div>
                        <strong>指导老师</strong>
                        <div className="person-chips">
                          {team.advisors.length ? (
                            team.advisors.map((advisor) => (
                              <span key={advisor.id}>
                                {advisor.display_name}
                                <small>{advisor.role === "first" ? "第一指导" : "第二指导"}</small>
                              </span>
                            ))
                          ) : (
                            <span className="muted-chip">待设置</span>
                          )}
                        </div>
                      </div>
                    </div>

                    <div className="team-submission-row">
                      <div>
                        <strong>作品状态</strong>
                        {team.submission ? (
                          <span>
                            <Badge tone={team.submission.status === "submitted" ? "green" : "neutral"}>
                              {team.submission.status === "submitted" ? "已提交" : "草稿"}
                            </Badge>
                            {team.submission.file_name && (
                              <small>{team.submission.file_name} · {formatBytes(team.submission.size_bytes)}</small>
                            )}
                          </span>
                        ) : (
                          <small>尚未上传作品</small>
                        )}
                      </div>
                      {team.submission?.file_name && (
                        <button className="small-button" onClick={() => void downloadSubmission(team)}>
                          <Icon name="download" size={15} /> 下载
                        </button>
                      )}
                    </div>

                    <div className="team-actions">
                      {(isSchoolAdmin || isPlatform) && team.status === "pending_school_review" && (
                        <>
                          <button className="small-button danger" onClick={() => void review(team, false)}>
                            退回
                          </button>
                          <button className="button button-primary compact" onClick={() => void review(team, true)}>
                            <Icon name="check" size={15} /> 通过校审
                          </button>
                        </>
                      )}
                      {canManage && team.status === "pending_school_review" && team.members.length < team.max_members && (
                        <button className="small-button" onClick={() => void openMembers(team)}>
                          <Icon name="plus" size={15} /> 添加队员
                        </button>
                      )}
                      {(isPlatform || isSchoolAdmin) && (
                        <button className="small-button" onClick={() => void openAdvisor(team)}>
                          设置指导老师
                        </button>
                      )}
                      {canSubmit && (
                        <button
                          className="button button-primary compact"
                          onClick={() => {
                            setSubmissionForm({ content: "", file: null });
                            setSubmissionTeam(team);
                          }}
                        >
                          <Icon name="upload" size={15} /> 提交作品
                        </button>
                      )}
                      {isPlatform && team.status === "approved" && (
                        <button className="small-button" onClick={() => void openAssignment(team)}>
                          指派专家
                        </button>
                      )}
                      {isExpert && (
                        <button
                          className="small-button"
                          onClick={() => {
                            setScoreForm({ score: 85, comment: "" });
                            setScoreTeam(team);
                          }}
                        >
                          专家评分
                        </button>
                      )}
                      {team.score_count > 0 && (
                        <button className="small-button" onClick={() => void openResults(team)}>
                          查看评分 · {team.average_score}
                        </button>
                      )}
                      {isPlatform && team.status === "approved" && team.stage === "preliminary" && finalTracks.length > 0 && (
                        <select
                          className="inline-select"
                          value={promoteTrack || finalTracks[0].id}
                          onChange={(event) => setPromoteTrack(event.target.value)}
                        >
                          {finalTracks.map((track) => (
                            <option key={track.id} value={track.id}>{track.name}</option>
                          ))}
                        </select>
                      )}
                      {isPlatform && team.status === "approved" && team.stage === "preliminary" && finalTracks.length > 0 && (
                        <button className="small-button" onClick={() => void promote(team)}>
                          <Icon name="medal" size={15} /> 晋级
                        </button>
                      )}
                    </div>
                  </article>
                );
              })}
            </div>
          ) : (
            <EmptyState
              icon="group"
              title="当前没有可见队伍"
              description={
                hasRole("student")
                  ? "创建队伍后，本校管理员将审核参赛资格。"
                  : "没有与你当前身份关联的队伍。"
              }
            />
          )}
        </section>

        <Modal open={teamOpen} title="创建参赛队伍" onClose={() => setTeamOpen(false)}>
          <form className="stack-form" onSubmit={createTeam}>
            <label>
              队伍名称
              <input
                required
                value={teamForm.name}
                onChange={(event) => setTeamForm({ ...teamForm, name: event.target.value })}
              />
            </label>
            <label>
              初赛赛道
              <select
                required
                value={teamForm.track_id}
                onChange={(event) => setTeamForm({ ...teamForm, track_id: event.target.value })}
              >
                <option value="">请选择赛道</option>
                {preliminaryTracks.map((track) => (
                  <option key={track.id} value={track.id}>{track.name}</option>
                ))}
              </select>
            </label>
            {!hasRole("student") && (
              <fieldset>
                <legend>选择队员（首位为队长）</legend>
                <div className="student-pick-list">
                  {students.map((student) => (
                    <label key={student.id} className="check-label">
                      <input
                        type="checkbox"
                        checked={teamForm.member_ids.includes(student.id)}
                        onChange={(event) => {
                          const ids = event.target.checked
                            ? [...teamForm.member_ids, student.id]
                            : teamForm.member_ids.filter((id) => id !== student.id);
                          setTeamForm({ ...teamForm, member_ids: ids });
                        }}
                      />
                      <span>{student.display_name}<small>@{student.username} · {student.school?.name}</small></span>
                    </label>
                  ))}
                </div>
              </fieldset>
            )}
            {hasRole("student") && (
              <p className="form-hint">你将以队长身份创建队伍，创建后可邀请本校学生加入。</p>
            )}
            <div className="form-actions">
              <button type="button" className="button button-secondary" onClick={() => setTeamOpen(false)}>取消</button>
              <button className="button button-primary">创建队伍</button>
            </div>
          </form>
        </Modal>

        <Modal
          open={rankingOpen}
          title={`赛事排名 · ${detail.title}`}
          onClose={() => setRankingOpen(false)}
          width="760px"
        >
          {rankings?.rankings.length ? (
            <div className="ranking-table">
              <div className="ranking-head">
                <span>名次</span>
                <span>队伍</span>
                <span>赛道</span>
                <span>专家评分</span>
              </div>
              {rankings.rankings.map((item) => (
                <div
                  key={item.team_id}
                  className={item.rank <= 3 ? `ranking-top rank-${item.rank}` : ""}
                >
                  <span className="ranking-number">{item.rank}</span>
                  <span>
                    <strong>{item.team_name}</strong>
                    <small>{item.school_name}</small>
                  </span>
                  <span>{item.track_name}</span>
                  <span>
                    <strong>{item.average_score ?? "—"}</strong>
                    <small>{item.score_count} 位专家</small>
                  </span>
                </div>
              ))}
              {!rankings.published && (
                <p className="ranking-note">
                  当前为管理预览，学生端仅在本赛事状态为“发布成绩”后可见。
                </p>
              )}
            </div>
          ) : (
            <EmptyState
              icon="medal"
              title="暂无排名"
              description="通过校审并获得有效评分的队伍会进入排名。"
            />
          )}
        </Modal>

        <Modal open={Boolean(memberTeam)} title={`邀请队员 · ${memberTeam?.name ?? ""}`} onClose={() => setMemberTeam(null)}>
          <form className="stack-form" onSubmit={addMember}>
            <label>
              本校学生
              <select value={selectedMember} onChange={(event) => setSelectedMember(event.target.value)} required>
                <option value="">请选择</option>
                {students.map((student) => (
                  <option key={student.id} value={student.id}>
                    {student.display_name} · @{student.username}
                  </option>
                ))}
              </select>
            </label>
            <div className="form-actions">
              <button type="button" className="button button-secondary" onClick={() => setMemberTeam(null)}>取消</button>
              <button className="button button-primary">邀请加入</button>
            </div>
          </form>
        </Modal>

        <Modal open={Boolean(submissionTeam)} title={`提交作品 · ${submissionTeam?.name ?? ""}`} onClose={() => setSubmissionTeam(null)}>
          <form className="stack-form" onSubmit={submitWork}>
            <div className="warning-banner">
              <Icon name="shield" size={18} />
              正式提交后作品及队伍名单将冻结，请确认材料完整。
            </div>
            {submissionTeam?.submission_kind === "zip" ? (
              <label className="file-drop">
                <Icon name="upload" size={26} />
                <strong>{submissionForm.file ? submissionForm.file.name : "上传完整作品 ZIP"}</strong>
                <span>最大 300 MB，仅队长可提交</span>
                <input
                  required
                  type="file"
                  accept=".zip,application/zip"
                  onChange={(event) =>
                    setSubmissionForm({ ...submissionForm, file: event.target.files?.[0] ?? null })
                  }
                />
              </label>
            ) : (
              <>
                <label>
                  分题答案
                  <textarea
                    rows={8}
                    required
                    value={submissionForm.content}
                    onChange={(event) =>
                      setSubmissionForm({ ...submissionForm, content: event.target.value })
                    }
                    placeholder="填写答案、结果说明或代码仓库地址…"
                  />
                </label>
                <label className="file-drop">
                  <Icon name="upload" size={22} />
                  <span>{submissionForm.file ? submissionForm.file.name : "可选：添加答案附件"}</span>
                  <input
                    type="file"
                    onChange={(event) =>
                      setSubmissionForm({ ...submissionForm, file: event.target.files?.[0] ?? null })
                    }
                  />
                </label>
              </>
            )}
            <div className="form-actions">
              <button type="button" className="button button-secondary" onClick={() => setSubmissionTeam(null)}>取消</button>
              <button className="button button-primary" disabled={saving}>
                {saving ? "提交中…" : "确认正式提交"}
              </button>
            </div>
          </form>
        </Modal>

        <Modal open={Boolean(assignmentTeam)} title={`指派专家 · ${assignmentTeam?.name ?? ""}`} onClose={() => setAssignmentTeam(null)}>
          <form className="stack-form" onSubmit={assignExpert}>
            <label>
              有效专家
              <select value={selectedExpert} onChange={(event) => setSelectedExpert(event.target.value)} required>
                <option value="">请选择专家</option>
                {experts.map((expert) => (
                  <option key={expert.id} value={expert.id}>
                    {expert.display_name} · @{expert.username}
                  </option>
                ))}
              </select>
            </label>
            <p className="form-hint">专家将只能读取和评审获指派队伍的作品。</p>
            <div className="form-actions">
              <button type="button" className="button button-secondary" onClick={() => setAssignmentTeam(null)}>取消</button>
              <button className="button button-primary">确认指派</button>
            </div>
          </form>
        </Modal>

        <Modal open={Boolean(scoreTeam)} title={`竞赛评分 · ${scoreTeam?.name ?? ""}`} onClose={() => setScoreTeam(null)}>
          <form className="stack-form" onSubmit={saveScore}>
            <label>
              百分制评分
              <input
                type="number"
                min="0"
                max="100"
                step="0.5"
                required
                value={scoreForm.score}
                onChange={(event) => setScoreForm({ ...scoreForm, score: Number(event.target.value) })}
              />
            </label>
            <label>
              评语与改进建议
              <textarea
                rows={6}
                value={scoreForm.comment}
                onChange={(event) => setScoreForm({ ...scoreForm, comment: event.target.value })}
              />
            </label>
            <div className="form-actions">
              <button type="button" className="button button-secondary" onClick={() => setScoreTeam(null)}>取消</button>
              <button className="button button-primary">保存评分</button>
            </div>
          </form>
        </Modal>

        <Modal open={Boolean(resultTeam)} title={`评分汇总 · ${resultTeam?.name ?? ""}`} onClose={() => { setResultTeam(null); setResults(null); }}>
          {results && (
            <div className="score-summary">
              <div className="score-average">
                <strong>{results.average ?? "—"}</strong>
                <span>专家平均分</span>
              </div>
              {results.scores.map((score, index) => (
                <article key={`${score.updated_at}-${index}`}>
                  <div><strong>{score.expert_name ?? `专家 ${index + 1}`}</strong><span>{score.score} 分</span></div>
                  <p>{score.comment || "未填写评语"}</p>
                  <small>{formatDate(score.updated_at)}</small>
                </article>
              ))}
            </div>
          )}
        </Modal>

        <Modal open={Boolean(advisorTeam)} title={`设置指导老师 · ${advisorTeam?.name ?? ""}`} onClose={() => setAdvisorTeam(null)}>
          <form className="stack-form" onSubmit={saveAdvisor}>
            <label>
              指导老师
              <select value={selectedAdvisor} onChange={(event) => setSelectedAdvisor(event.target.value)} required>
                <option value="">请选择</option>
                {advisors.map((advisor) => (
                  <option key={advisor.id} value={advisor.id}>{advisor.display_name}</option>
                ))}
              </select>
            </label>
            <label>
              指导关系
              <select value={advisorRole} onChange={(event) => setAdvisorRole(event.target.value)}>
                <option value="first">第一指导老师</option>
                <option value="second">第二指导老师</option>
              </select>
            </label>
            <div className="form-actions">
              <button type="button" className="button button-secondary" onClick={() => setAdvisorTeam(null)}>取消</button>
              <button className="button button-primary">保存指导关系</button>
            </div>
          </form>
        </Modal>

        <Modal open={trackOpen} title="添加竞赛赛道" onClose={() => setTrackOpen(false)}>
          <form className="grid-form" onSubmit={createTrack}>
            <label>
              赛道名称
              <input
                required
                value={trackForm.name}
                onChange={(event) => setTrackForm({ ...trackForm, name: event.target.value })}
              />
            </label>
            <label>
              赛段
              <select value={trackForm.stage} onChange={(event) => setTrackForm({ ...trackForm, stage: event.target.value })}>
                <option value="preliminary">初赛</option>
                <option value="final">决赛</option>
              </select>
            </label>
            <label>
              提交类型
              <select value={trackForm.submission_kind} onChange={(event) => setTrackForm({ ...trackForm, submission_kind: event.target.value })}>
                <option value="zip">完整 ZIP 作品</option>
                <option value="questions">分题答案</option>
              </select>
            </label>
            <label>
              人数限制
              <div className="inline-fields">
                <input type="number" min="1" value={trackForm.min_members} onChange={(event) => setTrackForm({ ...trackForm, min_members: Number(event.target.value) })} />
                <span>至</span>
                <input type="number" min="1" value={trackForm.max_members} onChange={(event) => setTrackForm({ ...trackForm, max_members: Number(event.target.value) })} />
              </div>
            </label>
            <label className="span-2">
              赛道说明
              <textarea rows={4} value={trackForm.description} onChange={(event) => setTrackForm({ ...trackForm, description: event.target.value })} />
            </label>
            <div className="form-actions span-2">
              <button type="button" className="button button-secondary" onClick={() => setTrackOpen(false)}>取消</button>
              <button className="button button-primary">添加赛道</button>
            </div>
          </form>
        </Modal>
      </div>
    );
  }

  return (
    <div className="page-container competitions-page">
      <section className="page-title-row">
        <div>
          <span className="eyebrow">COMPETITION</span>
          <h1>竞赛报名系统</h1>
          <p>从报名组队、本校审核，到作品提交和专家评审，一条流程清晰留痕。</p>
        </div>
        {isPlatform && (
          <button className="button button-primary" onClick={() => setCreateOpen(true)}>
            <Icon name="plus" size={17} /> 新建赛事
          </button>
        )}
      </section>

      {competitions.length ? (
        <>
          <section className="competition-feature">
            <div className="competition-feature-copy">
              <span className="eyebrow light">FEATURED EVENT</span>
              <h2>{competitions[0].title}</h2>
              <p>{competitions[0].description}</p>
              <div>
                <Badge tone="green">{statusLabels[competitions[0].status].label}</Badge>
                <span>{competitions[0].approved_team_count} 支已通过队伍</span>
              </div>
              <button className="button button-light" onClick={() => setParams({ event: competitions[0].id })}>
                进入赛事 <Icon name="arrow" size={17} />
              </button>
            </div>
            <div className="competition-orbit">
              <span><Icon name="trophy" size={52} /></span>
              <i />
              <i />
              <i />
            </div>
          </section>

          <section className="competition-list">
            {competitions.map((competition) => (
              <button key={competition.id} onClick={() => setParams({ event: competition.id })}>
                <div className="competition-list-top">
                  <span className="competition-symbol"><Icon name="trophy" size={24} /></span>
                  <Badge tone={statusLabels[competition.status].tone}>
                    {statusLabels[competition.status].label}
                  </Badge>
                </div>
                <h2>{competition.title}</h2>
                <p>{competition.description}</p>
                <div className="competition-list-meta">
                  <span><Icon name="group" size={15} /> {competition.team_count} 支队伍</span>
                  <span><Icon name="medal" size={15} /> {competition.tracks.length} 个赛道</span>
                </div>
                <div className="competition-list-foot">
                  <span>报名截止 {formatDate(competition.registration_end)}</span>
                  <Icon name="arrow" size={18} />
                </div>
              </button>
            ))}
          </section>
        </>
      ) : (
        <div className="panel">
          <EmptyState icon="trophy" title="暂无竞赛" description="平台管理员发布赛事后会显示在这里。" />
        </div>
      )}

      <Modal open={createOpen} title="新建竞赛" onClose={() => setCreateOpen(false)} width="720px">
        <form className="grid-form" onSubmit={createCompetition}>
          <label className="span-2">
            赛事名称
            <input required value={competitionForm.title} onChange={(event) => setCompetitionForm({ ...competitionForm, title: event.target.value })} />
          </label>
          <label className="span-2">
            赛事简介
            <textarea rows={4} value={competitionForm.description} onChange={(event) => setCompetitionForm({ ...competitionForm, description: event.target.value })} />
          </label>
          <label>
            赛事状态
            <select value={competitionForm.status} onChange={(event) => setCompetitionForm({ ...competitionForm, status: event.target.value })}>
              <option value="draft">草稿</option>
              <option value="registration">开放报名</option>
              <option value="running">进行中</option>
              <option value="reviewing">评审中</option>
              <option value="published">已发布成绩</option>
              <option value="ended">已结束</option>
            </select>
          </label>
          <span />
          <label>
            报名开始
            <input type="datetime-local" required value={competitionForm.registration_start} onChange={(event) => setCompetitionForm({ ...competitionForm, registration_start: event.target.value })} />
          </label>
          <label>
            报名截止
            <input type="datetime-local" required value={competitionForm.registration_end} onChange={(event) => setCompetitionForm({ ...competitionForm, registration_end: event.target.value })} />
          </label>
          <label>
            作品提交开始
            <input type="datetime-local" required value={competitionForm.submission_start} onChange={(event) => setCompetitionForm({ ...competitionForm, submission_start: event.target.value })} />
          </label>
          <label>
            作品提交截止
            <input type="datetime-local" required value={competitionForm.submission_end} onChange={(event) => setCompetitionForm({ ...competitionForm, submission_end: event.target.value })} />
          </label>
          <div className="form-actions span-2">
            <button type="button" className="button button-secondary" onClick={() => setCreateOpen(false)}>取消</button>
            <button className="button button-primary" disabled={saving}>{saving ? "创建中…" : "创建并配置赛道"}</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
