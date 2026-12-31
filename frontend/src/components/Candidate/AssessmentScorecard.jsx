import React, { useState } from 'react';
import axios from 'axios';
import { getApiUrl } from '../../utils/api';
import {
  CheckCircle, AlertTriangle, ShieldCheck, Target,
  TrendingUp, Award, Mail, Phone, MapPin, Globe,
  GraduationCap, FolderGit2, History, Trash2, Edit3, Save, X
} from 'lucide-react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell } from 'recharts';

function CircularScoreBadge({ score, size = 112, strokeWidth = 9 }) {
  const safeScore = typeof score === 'number' ? Math.min(Math.max(score, 0), 100) : 0;
  const radius = (size - strokeWidth) / 2;
  const circumference = radius * 2 * Math.PI;
  const offset = circumference - (safeScore / 100) * circumference;

  let strokeColor = 'stroke-blue-600';
  if (safeScore < 60) strokeColor = 'stroke-amber-500';
  if (safeScore < 45) strokeColor = 'stroke-rose-500';

  return (
    <div className="relative flex items-center justify-center flex-shrink-0" style={{ width: size, height: size }}>
      <svg className="transform -rotate-90" width={size} height={size}>
        <circle
          className="stroke-slate-200"
          fill="transparent"
          strokeWidth={strokeWidth}
          r={radius}
          cx={size / 2}
          cy={size / 2}
        />
        <circle
          className={`${strokeColor} transition-all duration-700 ease-out`}
          fill="transparent"
          strokeWidth={strokeWidth}
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          strokeLinecap="round"
          r={radius}
          cx={size / 2}
          cy={size / 2}
        />
      </svg>
      <div className="absolute text-center">
        <span className="text-2xl font-bold text-slate-900 tracking-tight">{safeScore}</span>
        <span className="text-[10px] text-slate-500 block font-semibold uppercase">/ 100</span>
      </div>
    </div>
  );
}

export default function AssessmentScorecard({ profile, history = [], onDeleteProfile, onProfileUpdated }) {
  if (!profile) return null;

  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState('');
  const [editForm, setEditForm] = useState({
    name: profile.name || '',
    location: profile.location || '',
    experience_years: profile.experience_years ?? 0,
    recommended_role: profile.recommended_role || '',
    skills_csv: (profile.skills || []).join(', '),
    certs_csv: (profile.certifications || []).join(', '),
  });

  const handleSaveEdits = async (e) => {
    e.preventDefault();
    setSaving(true);
    setSaveError('');
    try {
      const payload = {
        name: editForm.name,
        location: editForm.location,
        experience_years: Number(editForm.experience_years) || 0,
        recommended_role: editForm.recommended_role,
        skills: editForm.skills_csv.split(',').map((s) => s.trim()).filter(Boolean),
        certifications: editForm.certs_csv.split(',').map((s) => s.trim()).filter(Boolean),
      };
      const res = await axios.put(getApiUrl(`/api/candidates/profile/${profile.user_id}`), payload);
      if (res.data?.profile && onProfileUpdated) {
        onProfileUpdated(res.data.profile);
      }
      setEditing(false);
    } catch (err) {
      setSaveError(err.response?.data?.detail || 'Failed to save profile edits.');
    } finally {
      setSaving(false);
    }
  };

  const hasResumeScore = typeof profile.resume_score === 'number';
  const hasAtsScore = typeof profile.ats_score === 'number';
  const hasMatchPct = typeof profile.match_percentage === 'number';
  const hasSalary = typeof profile.predicted_salary === 'number';
  const expYears = typeof profile.experience_years === 'number' ? profile.experience_years : null;

  const skills = Array.isArray(profile.skills) ? profile.skills : [];
  const inferredSkills = Array.isArray(profile.inferred_skills) ? profile.inferred_skills : [];
  const transferableSkills = Array.isArray(profile.transferable_skills) ? profile.transferable_skills : [];
  const missingSkills = Array.isArray(profile.missing_skills) ? profile.missing_skills : [];
  const education = Array.isArray(profile.education) ? profile.education : [];
  const projects = Array.isArray(profile.projects) ? profile.projects : [];
  const verifiedByUser = Boolean(profile.extraction_provenance?.verified_by_user);

  const gapChartData = [
    { name: 'Present Skills', count: skills.length, fill: '#2563eb' },
    { name: 'Missing Gaps', count: missingSkills.length, fill: '#f59e0b' },
  ];

  return (
    <div className="space-y-6">
      {/* Top Real Metrics */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-5 rounded-2xl bg-white border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-medium text-slate-500">Resume Content Score</span>
            <Target className="w-4 h-4 text-blue-600" />
          </div>
          <div className="flex items-baseline gap-1.5">
            <span className="text-2xl font-bold text-slate-900">{hasResumeScore ? profile.resume_score : '—'}</span>
            {hasResumeScore && <span className="text-xs text-slate-500">/ 100</span>}
          </div>
          <span className="text-[11px] text-slate-500 block mt-1">Structure &amp; quantified evidence</span>
        </div>

        <div className="p-5 rounded-2xl bg-white border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-medium text-slate-500">ATS Formatting</span>
            <ShieldCheck className="w-4 h-4 text-emerald-600" />
          </div>
          <div className="flex items-baseline gap-1.5">
            <span className="text-2xl font-bold text-slate-900">{hasAtsScore ? profile.ats_score : '—'}</span>
            {hasAtsScore && <span className="text-xs text-slate-500">/ 100</span>}
          </div>
          <span className="text-[11px] text-slate-500 block mt-1">Section &amp; contact parseability</span>
        </div>

        <div className="p-5 rounded-2xl bg-white border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-medium text-slate-500">Market Skill Match</span>
            <TrendingUp className="w-4 h-4 text-blue-600" />
          </div>
          <div className="flex items-baseline gap-1">
            <span className="text-2xl font-bold text-slate-900">{hasMatchPct ? `${profile.match_percentage}%` : '—'}</span>
          </div>
          <span className="text-[11px] text-slate-500 block mt-1">Overlap with matched market roles</span>
        </div>

        <div className="p-5 rounded-2xl bg-white border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-medium text-slate-500">Estimated Compensation</span>
            <Award className="w-4 h-4 text-indigo-600" />
          </div>
          <div className="flex items-baseline gap-1.5">
            <span className="text-2xl font-bold text-slate-900">{hasSalary ? profile.predicted_salary : '—'}</span>
            {hasSalary && <span className="text-xs text-indigo-600 font-semibold">LPA (est.)</span>}
          </div>
          <span className="text-[11px] text-slate-500 block mt-1">
            {profile.salary_range_lpa ? `Dataset range: ${profile.salary_range_lpa} LPA` : 'Estimate — not guaranteed'}
          </span>
        </div>
      </div>

      {/* Profile Summary & Extracted Resume Details */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left: Role Summary & Contact */}
        <div className="p-6 rounded-2xl bg-white border border-slate-200 shadow-sm flex flex-col justify-between">
          <div className="flex flex-col items-center text-center">
            <CircularScoreBadge score={hasResumeScore ? profile.resume_score : 0} size={112} />
            <h2 className="text-lg font-bold text-slate-900 mt-4 break-words">
              {profile.recommended_role || 'Role Not Determined'}
            </h2>
            <div className="flex flex-wrap items-center justify-center gap-1.5 mt-2">
              <span className="px-2.5 py-0.5 rounded-full text-xs font-medium bg-blue-50 text-blue-700 border border-blue-200">
                {profile.predicted_level || 'Level N/A'}
                {expYears !== null ? ` · ${expYears} yrs exp` : ''}
              </span>
              {verifiedByUser && (
                <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">
                  Verified
                </span>
              )}
            </div>
          </div>

          <div className="mt-6 pt-5 border-t border-slate-100 space-y-2.5 text-xs text-slate-600">
            {profile.email && (
              <div className="flex items-center gap-2 truncate">
                <Mail className="w-3.5 h-3.5 text-slate-400 flex-shrink-0" />
                <span className="truncate">{profile.email}</span>
              </div>
            )}
            {profile.phone && (
              <div className="flex items-center gap-2 truncate">
                <Phone className="w-3.5 h-3.5 text-slate-400 flex-shrink-0" />
                <span className="truncate">{profile.phone}</span>
              </div>
            )}
            {profile.location && (
              <div className="flex items-center gap-2 truncate">
                <MapPin className="w-3.5 h-3.5 text-slate-400 flex-shrink-0" />
                <span className="truncate">{profile.location}</span>
              </div>
            )}
            {(profile.github_url || profile.linkedin_url) && (
              <div className="flex flex-wrap gap-2 pt-1">
                {profile.github_url && (
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-100 border border-slate-200 text-[11px] text-slate-700">
                    <Globe className="w-3 h-3 text-slate-500" />
                    GitHub detected
                  </span>
                )}
                {profile.linkedin_url && (
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-100 border border-slate-200 text-[11px] text-slate-700">
                    <Globe className="w-3 h-3 text-slate-500" />
                    LinkedIn detected
                  </span>
                )}
              </div>
            )}
          </div>

          <div className="mt-5 flex flex-col gap-2">
            <button
              type="button"
              onClick={() => setEditing(!editing)}
              className="w-full flex items-center justify-center gap-1.5 py-2 px-3 rounded-xl bg-slate-50 border border-slate-200 hover:border-blue-500 text-xs font-semibold text-slate-700 transition-colors"
            >
              {editing ? <X className="w-3.5 h-3.5" /> : <Edit3 className="w-3.5 h-3.5" />}
              <span>{editing ? 'Cancel Editing' : 'Edit & Verify Extracted Info'}</span>
            </button>
            {onDeleteProfile && (
              <button
                type="button"
                onClick={onDeleteProfile}
                className="w-full flex items-center justify-center gap-1.5 py-2 px-3 rounded-xl border border-slate-200 hover:border-rose-300 text-xs text-slate-500 hover:text-rose-600 transition-colors"
              >
                <Trash2 className="w-3.5 h-3.5" />
                <span>Remove This Analysis</span>
              </button>
            )}
          </div>
        </div>

        {/* Right: Extracted Skills, Education & Projects (or Edit Form) */}
        <div className="lg:col-span-2 p-6 rounded-2xl bg-white border border-slate-200 shadow-sm space-y-6">
          {editing ? (
            <form onSubmit={handleSaveEdits} className="space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-slate-900">Verify &amp; Correct Extracted Profile</h3>
                <span className="text-[11px] text-slate-500">Recalculates matches on save</span>
              </div>
              {saveError && (
                <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 text-xs">{saveError}</div>
              )}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Full Name</label>
                  <input type="text" value={editForm.name} onChange={(e) => setEditForm({ ...editForm, name: e.target.value })} className="w-full px-3 py-2 rounded-lg bg-slate-50 border border-slate-300 text-xs text-slate-900" />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Target Role</label>
                  <input type="text" value={editForm.recommended_role} onChange={(e) => setEditForm({ ...editForm, recommended_role: e.target.value })} className="w-full px-3 py-2 rounded-lg bg-slate-50 border border-slate-300 text-xs text-slate-900" />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Location</label>
                  <input type="text" value={editForm.location} onChange={(e) => setEditForm({ ...editForm, location: e.target.value })} className="w-full px-3 py-2 rounded-lg bg-slate-50 border border-slate-300 text-xs text-slate-900" />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Experience (Years)</label>
                  <input type="number" step="0.5" min="0" value={editForm.experience_years} onChange={(e) => setEditForm({ ...editForm, experience_years: e.target.value })} className="w-full px-3 py-2 rounded-lg bg-slate-50 border border-slate-300 text-xs text-slate-900" />
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Skills (comma-separated)</label>
                <textarea rows={2} value={editForm.skills_csv} onChange={(e) => setEditForm({ ...editForm, skills_csv: e.target.value })} className="w-full px-3 py-2 rounded-lg bg-slate-50 border border-slate-300 text-xs text-slate-900" />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Certifications (comma-separated)</label>
                <input type="text" value={editForm.certs_csv} onChange={(e) => setEditForm({ ...editForm, certs_csv: e.target.value })} className="w-full px-3 py-2 rounded-lg bg-slate-50 border border-slate-300 text-xs text-slate-900" />
              </div>
              <button type="submit" disabled={saving} className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold">
                <Save className="w-3.5 h-3.5" />
                <span>{saving ? 'Saving...' : 'Save Verified Profile'}</span>
              </button>
            </form>
          ) : (
            <>
              <div>
                <div className="flex items-center justify-between gap-2 mb-3">
                  <h3 className="text-sm font-bold text-slate-900">Extracted Technical Skills ({skills.length})</h3>
                  <span className="text-[11px] text-slate-500">
                    {inferredSkills.length} inferred · {transferableSkills.length} transferable
                  </span>
                </div>
                {skills.length > 0 ? (
                  <div className="flex flex-wrap gap-1.5">
                    {skills.map((skill, idx) => (
                      <span
                        key={idx}
                        className="px-2.5 py-1 rounded-lg bg-blue-50 border border-blue-200 text-xs font-medium text-blue-800"
                      >
                        {skill}
                      </span>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-slate-500">No explicit technical skills were detected in the uploaded file.</p>
                )}
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-5 pt-4 border-t border-slate-100">
                <div>
                  <div className="flex items-center gap-2 text-xs font-bold text-slate-900 mb-2.5">
                    <GraduationCap className="w-4 h-4 text-blue-600" />
                    <span>Education ({education.length})</span>
                  </div>
                  {education.length > 0 ? (
                    <div className="space-y-2">
                      {education.slice(0, 3).map((edu, idx) => (
                        <div key={idx} className="p-2.5 rounded-xl bg-slate-50 border border-slate-200 text-xs">
                          <div className="font-semibold text-slate-900">{edu.degree || 'Degree'}</div>
                          <div className="text-slate-500 mt-0.5">
                            {[edu.field_of_study, edu.institution].filter(Boolean).join(' · ') || 'Extracted from resume'}
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-xs text-slate-500">No structured education entries detected.</p>
                  )}
                </div>

                <div>
                  <div className="flex items-center gap-2 text-xs font-bold text-slate-900 mb-2.5">
                    <FolderGit2 className="w-4 h-4 text-blue-600" />
                    <span>Projects ({projects.length})</span>
                  </div>
                  {projects.length > 0 ? (
                    <div className="space-y-2">
                      {projects.slice(0, 3).map((proj, idx) => (
                        <div key={idx} className="p-2.5 rounded-xl bg-slate-50 border border-slate-200 text-xs">
                          <div className="font-semibold text-slate-900 truncate">{proj.name || `Project ${idx + 1}`}</div>
                          {proj.description && (
                            <div className="text-slate-500 mt-0.5 line-clamp-2">{proj.description}</div>
                          )}
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-xs text-slate-500">No separate project entries detected.</p>
                  )}
                </div>
              </div>
            </>
          )}
        </div>
      </div>

      {/* Skills Gap Overview Chart & Missing Skills + History */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="p-6 rounded-2xl bg-white border border-slate-200 shadow-sm">
          <h3 className="font-bold text-slate-900 text-sm mb-1">Skills Gap Overview</h3>
          <p className="text-xs text-slate-500 mb-4">Extracted skills vs. missing target-role requirements</p>
          <div className="h-44 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={gapChartData} margin={{ top: 5, right: 10, left: -20, bottom: 5 }}>
                <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#475569' }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748b' }} />
                <Tooltip />
                <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                  {gapChartData.map((entry, idx) => (
                    <Cell key={idx} fill={entry.fill} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="p-6 rounded-2xl bg-white border border-slate-200 shadow-sm">
          <div className="flex items-center gap-2 mb-3 text-amber-600">
            <AlertTriangle className="w-4 h-4 flex-shrink-0" />
            <h3 className="font-bold text-slate-900 text-sm">Missing Market Skills</h3>
          </div>
          {missingSkills.length > 0 ? (
            <div className="space-y-2 text-xs">
              {missingSkills.map((skill, i) => (
                <div key={i} className="flex items-center justify-between bg-amber-50 border border-amber-200 p-2.5 rounded-xl">
                  <span className="font-medium text-amber-900">{skill}</span>
                  <span className="text-[11px] text-amber-700 font-medium">Gap</span>
                </div>
              ))}
            </div>
          ) : (
            <div className="flex items-center gap-2 text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 p-3 rounded-xl">
              <CheckCircle className="w-4 h-4 flex-shrink-0" />
              <span>Your extracted skills cover the primary requirements of matched postings.</span>
            </div>
          )}
        </div>

        <div className="p-6 rounded-2xl bg-white border border-slate-200 shadow-sm">
          <div className="flex items-center gap-2 mb-3 text-blue-600">
            <History className="w-4 h-4 flex-shrink-0" />
            <h3 className="font-bold text-slate-900 text-sm">Recent Analysis History</h3>
          </div>
          {history.length > 0 ? (
            <div className="space-y-2 text-xs">
              {history.slice(0, 4).map((item, i) => (
                <div key={i} className="flex items-center justify-between gap-3 p-2.5 rounded-xl bg-slate-50 border border-slate-200">
                  <div className="min-w-0">
                    <div className="font-semibold text-slate-900 truncate">{item.filename || 'Resume'}</div>
                    <div className="text-slate-500 truncate">{item.recommended_role || 'Analyzed'}</div>
                  </div>
                  <div className="text-right flex-shrink-0">
                    <div className="font-semibold text-slate-900">{typeof item.resume_score === 'number' ? `${item.resume_score}/100` : '—'}</div>
                    <div className="text-[11px] text-slate-500">{item.skills_count || 0} skills</div>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-slate-500">Your current session analysis will appear here.</p>
          )}
        </div>
      </div>
    </div>
  );
}
