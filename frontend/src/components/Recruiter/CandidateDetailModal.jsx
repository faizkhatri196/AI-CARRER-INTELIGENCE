import React, { useState } from 'react';
import axios from 'axios';
import { getApiUrl } from '../../utils/api';
import { 
  X, CheckCircle, AlertTriangle, Sparkles, Layers, 
  Quote, ShieldAlert, Star, Edit3, Loader2, Award
} from 'lucide-react';

export default function CandidateDetailModal({ candidate, jobId, onClose, onCandidateUpdated }) {
  if (!candidate) return null;

  const [overrideScore, setOverrideScore] = useState(candidate.overall_fit_score || 75);
  const [shortlistStatus, setShortlistStatus] = useState(candidate.shortlisted || false);
  const [reviewNotes, setReviewNotes] = useState(candidate.human_override?.review_notes || '');
  const [savingOverride, setSavingOverride] = useState(false);
  const [overrideSaved, setOverrideSaved] = useState(false);
  const [pipelineStage, setPipelineStage] = useState(candidate.pipeline_stage || 'New');
  const [savingStage, setSavingStage] = useState(false);
  const [interviewAt, setInterviewAt] = useState('');
  const [interviewType, setInterviewType] = useState('Technical Interview');
  const [interviewSaved, setInterviewSaved] = useState('');

  const handleStageChange = async (newStage) => {
    setPipelineStage(newStage);
    setSavingStage(true);
    try {
      await axios.patch(getApiUrl(`/api/screening/candidates/${candidate.candidate_id}/stage`), {
        stage: newStage,
        notes: `Moved to ${newStage}`
      });
      onCandidateUpdated && onCandidateUpdated();
    } catch (err) {
      console.error('Stage update failed:', err);
    } finally {
      setSavingStage(false);
    }
  };

  const handleScheduleInterview = async (e) => {
    e.preventDefault();
    if (!interviewAt) return;
    try {
      await axios.post(getApiUrl(`/api/screening/candidates/${candidate.candidate_id}/interview`), {
        scheduled_at: interviewAt,
        interview_type: interviewType,
        interviewer: 'Hiring Team'
      });
      setPipelineStage('Interview');
      setInterviewSaved('Interview scheduled.');
      setInterviewAt('');
      onCandidateUpdated && onCandidateUpdated();
    } catch (err) {
      console.error('Interview schedule failed:', err);
    }
  };

  const cat = candidate.category_scores || {};

  const handleSaveOverride = async (e) => {
    e.preventDefault();
    setSavingOverride(true);
    try {
      await axios.post(getApiUrl('/api/screening/candidates/override'), {
        candidate_id: candidate.candidate_id,
        job_id: jobId,
        adjusted_score: parseInt(overrideScore),
        shortlist_status: shortlistStatus,
        review_notes: reviewNotes
      });
      setOverrideSaved(true);
      setTimeout(() => setOverrideSaved(false), 2000);
      onCandidateUpdated && onCandidateUpdated();
    } catch (err) {
      console.error("Override save failed:", err);
    } finally {
      setSavingOverride(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-4 bg-black/80 backdrop-blur-sm animate-in fade-in">
      <div className="w-full max-w-3xl bg-[#0f172a] border border-gray-800 rounded-3xl p-5 sm:p-8 shadow-2xl max-h-[92vh] overflow-y-auto relative">
        <button
          onClick={onClose}
          className="absolute top-4 right-4 text-gray-400 hover:text-white p-2 rounded-xl hover:bg-gray-800 transition-colors min-h-[44px] min-w-[44px] flex items-center justify-center"
          aria-label="Close dialog"
        >
          <X className="w-5 h-5" />
        </button>

        {/* Header */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-4 border-b border-gray-800 gap-3 pr-8 sm:pr-0">
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-lg sm:text-xl font-bold text-white break-words">{candidate.name}</h3>
              {candidate.shortlisted && (
                <span className="text-[10px] font-bold text-amber-400 bg-amber-500/10 border border-amber-500/20 px-2 py-0.5 rounded-full flex-shrink-0">
                  Shortlisted
                </span>
              )}
            </div>
            <p className="text-xs text-gray-400 mt-0.5 break-words">
              {candidate.email} • {candidate.experience_years} years verified experience
            </p>
          </div>

          <div className="flex items-center gap-3">
            <div className="text-left sm:text-right">
              <span className="text-2xl sm:text-3xl font-extrabold text-white">{candidate.overall_fit_score}</span>
              <span className="text-xs text-gray-400">/ 100</span>
            </div>
          </div>
        </div>

        <div className="mt-5 space-y-5">
          {/* 8-Dimension Category Breakdown */}
          <div className="p-4 sm:p-5 rounded-2xl bg-gray-900 border border-gray-800">
            <h4 className="text-xs font-bold uppercase tracking-wider text-gray-400 mb-3">Multidimensional Evaluation</h4>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs">
              <div className="p-2.5 rounded-xl bg-gray-950 border border-gray-800">
                <span className="text-[10px] text-gray-400 block">Required Skills</span>
                <span className="font-bold text-white text-sm">{cat.required_skills || 0} <span className="text-gray-500 text-xs">/ 25</span></span>
              </div>
              <div className="p-2.5 rounded-xl bg-gray-950 border border-gray-800">
                <span className="text-[10px] text-gray-400 block">Experience</span>
                <span className="font-bold text-white text-sm">{cat.experience || 0} <span className="text-gray-500 text-xs">/ 15</span></span>
              </div>
              <div className="p-2.5 rounded-xl bg-gray-950 border border-gray-800">
                <span className="text-[10px] text-gray-400 block">Project Evidence</span>
                <span className="font-bold text-white text-sm">{cat.projects || 0} <span className="text-gray-500 text-xs">/ 15</span></span>
              </div>
              <div className="p-2.5 rounded-xl bg-gray-950 border border-gray-800">
                <span className="text-[10px] text-gray-400 block">Semantic Match</span>
                <span className="font-bold text-white text-sm">{cat.semantic_relevance || 0} <span className="text-gray-500 text-xs">/ 15</span></span>
              </div>
            </div>
          </div>

          {/* Strengths and Missing Requirements */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="p-4 rounded-2xl bg-emerald-500/5 border border-emerald-500/15">
              <h5 className="text-xs font-bold text-emerald-400 flex items-center gap-1.5 mb-2">
                <CheckCircle className="w-4 h-4 flex-shrink-0" /> Verified Strengths
              </h5>
              <ul className="space-y-1.5 text-xs text-gray-300">
                {candidate.strengths && candidate.strengths.map((s, i) => (
                  <li key={i} className="flex items-start gap-1.5">
                    <span className="text-emerald-400 flex-shrink-0">•</span>
                    <span className="break-words">{s}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="p-4 rounded-2xl bg-amber-500/5 border border-amber-500/15">
              <h5 className="text-xs font-bold text-amber-400 flex items-center gap-1.5 mb-2">
                <AlertTriangle className="w-4 h-4 flex-shrink-0" /> Missing Role Requirements
              </h5>
              <ul className="space-y-1.5 text-xs text-gray-300">
                {candidate.missing_skills && candidate.missing_skills.length > 0 ? (
                  candidate.missing_skills.map((m, i) => (
                    <li key={i} className="flex items-start gap-1.5">
                      <span className="text-amber-400 flex-shrink-0">•</span>
                      <span className="break-words">{m}</span>
                    </li>
                  ))
                ) : (
                  <li className="text-gray-400">All required skills are covered.</li>
                )}
              </ul>
            </div>
          </div>

          {/* Inferred Hidden Skills with Evidence Quotes */}
          {candidate.inferred_skills && candidate.inferred_skills.length > 0 && (
            <div className="p-4 sm:p-5 rounded-2xl bg-gray-900 border border-gray-800">
              <h5 className="text-xs font-bold text-white flex items-center gap-2 mb-3">
                <Sparkles className="w-4 h-4 text-emerald-400 flex-shrink-0" />
                <span>Inferred Capabilities Proven in Projects</span>
              </h5>
              <div className="space-y-2">
                {candidate.inferred_skills.slice(0, 3).map((inf, i) => (
                  <div key={i} className="p-3 rounded-xl bg-gray-950 border border-gray-800 text-xs">
                    <div className="flex justify-between items-center mb-1">
                      <span className="font-bold text-emerald-300">{inf.skill}</span>
                      <span className="text-[10px] text-gray-500">{Math.round((inf.confidence || 0.9) * 100)}% Confidence</span>
                    </div>
                    {inf.evidence && (
                      <p className="text-gray-400 text-[11px] italic break-words">"{inf.evidence}"</p>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Human Recruiter Override & Notes Form */}
          <div className="p-4 sm:p-5 rounded-2xl bg-indigo-950/20 border border-indigo-500/30">
            <h5 className="text-xs font-bold text-indigo-300 flex items-center gap-2 mb-3">
              <Edit3 className="w-4 h-4 flex-shrink-0" />
              <span>Human Authority & Recruiter Override (Decision-Support Audit Trail)</span>
            </h5>
            <form onSubmit={handleSaveOverride} className="space-y-3">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div>
                  <label className="block text-gray-300 mb-1">Adjust Overall Fit Score (0-100)</label>
                  <input
                    type="number"
                    min="0"
                    max="100"
                    value={overrideScore}
                    onChange={(e) => setOverrideScore(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-gray-900 border border-gray-700 text-white font-bold min-h-[40px]"
                  />
                </div>
                <div className="flex items-center gap-2 pt-2 sm:pt-6">
                  <label className="flex items-center gap-2 cursor-pointer text-gray-300 select-none">
                    <input
                      type="checkbox"
                      checked={shortlistStatus}
                      onChange={(e) => setShortlistStatus(e.target.checked)}
                      className="accent-indigo-500 w-4 h-4"
                    />
                    <span className="font-semibold">Shortlist Candidate</span>
                  </label>
                </div>
              </div>

              <div>
                <label className="block text-gray-300 text-xs mb-1">Evaluation & Override Notes (Logged to Audit Trail)</label>
                <textarea
                  rows={2}
                  value={reviewNotes}
                  onChange={(e) => setReviewNotes(e.target.value)}
                  placeholder="Record justification for score override or technical interview feedback..."
                  className="w-full px-3 py-2 rounded-xl bg-gray-900 border border-gray-700 text-xs text-white focus:outline-none focus:border-indigo-500"
                />
              </div>

              <div className="flex flex-col sm:flex-row justify-between items-stretch sm:items-center gap-2 pt-2">
                <span className="text-[11px] text-emerald-400 font-semibold">
                  {overrideSaved && 'Override logged successfully!'}
                </span>
                <button
                  type="submit"
                  disabled={savingOverride}
                  className="px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white font-semibold text-xs transition-colors disabled:opacity-50 min-h-[44px]"
                >
                  {savingOverride ? 'Logging Override...' : 'Save Recruiter Override'}
                </button>
              </div>
            </form>
          </div>

          {/* Recruitment Pipeline Stage & Interview Scheduling */}
          <div className="p-4 sm:p-5 rounded-2xl bg-gray-900/60 border border-gray-800 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
              <h4 className="text-xs font-bold text-gray-200 uppercase tracking-wider">Recruitment Pipeline &amp; Interview</h4>
              <div className="flex items-center gap-2">
                <label className="text-xs text-gray-400">Stage:</label>
                <select
                  value={pipelineStage}
                  disabled={savingStage}
                  onChange={(e) => handleStageChange(e.target.value)}
                  className="px-2.5 py-1.5 rounded-lg bg-gray-900 border border-gray-700 text-xs text-white"
                >
                  {['New', 'Screening', 'Shortlisted', 'Assessment', 'Interview', 'Offer', 'Hired', 'Rejected', 'Withdrawn'].map((st) => (
                    <option key={st} value={st}>{st}</option>
                  ))}
                </select>
              </div>
            </div>

            <form onSubmit={handleScheduleInterview} className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 items-end text-xs">
              <div>
                <label className="block text-gray-400 mb-1">Interview Date &amp; Time</label>
                <input
                  type="datetime-local"
                  required
                  value={interviewAt}
                  onChange={(e) => setInterviewAt(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg bg-gray-900 border border-gray-700 text-white"
                />
              </div>
              <div>
                <label className="block text-gray-400 mb-1">Round Type</label>
                <select
                  value={interviewType}
                  onChange={(e) => setInterviewType(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg bg-gray-900 border border-gray-700 text-white"
                >
                  <option value="Phone Screen">Phone Screen</option>
                  <option value="Technical Interview">Technical Interview</option>
                  <option value="System Design">System Design</option>
                  <option value="Final Loop">Final Loop</option>
                </select>
              </div>
              <button
                type="submit"
                className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-semibold min-h-[38px]"
              >
                Schedule Interview
              </button>
            </form>
            {interviewSaved && <p className="text-xs text-emerald-400">{interviewSaved}</p>}
          </div>
        </div>
      </div>
    </div>
  );
}
