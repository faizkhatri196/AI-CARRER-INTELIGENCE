import React, { useState, useEffect } from 'react';
import axios from 'axios';
import { getApiUrl } from '../../utils/api';
import {
  Briefcase, UploadCloud, Users, BarChart3, Cpu,
  Loader2, CheckCircle2, Calendar, LayoutDashboard
} from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts';

import JobOpeningsManager from './JobOpeningsManager';
import BatchUploadModal from './BatchUploadModal';
import CandidateRankingTable from './CandidateRankingTable';
import CandidateDetailModal from './CandidateDetailModal';
import CandidateCompareModal from './CandidateCompareModal';
import RecruiterAnalyticsView from './RecruiterAnalyticsView';
import MLEvaluationView from './MLEvaluationView';

export default function RecruiterDashboard({ user }) {
  const [jobs, setJobs] = useState([]);
  const [selectedJob, setSelectedJob] = useState(null);
  const [candidates, setCandidates] = useState([]);
  const [loadingCandidates, setLoadingCandidates] = useState(false);
  const [anonymize, setAnonymize] = useState(false);
  const [activeTab, setActiveTab] = useState('overview');

  const [isBatchUploadOpen, setIsBatchUploadOpen] = useState(false);
  const [selectedCandidate, setSelectedCandidate] = useState(null);
  const [selectedCompareIds, setSelectedCompareIds] = useState([]);
  const [isCompareOpen, setIsCompareOpen] = useState(false);
  const [compareCandidatesList, setCompareCandidatesList] = useState([]);

  useEffect(() => {
    fetchJobs();
  }, []);

  useEffect(() => {
    if (selectedJob?.id) {
      fetchCandidates(selectedJob.id, anonymize);
    }
  }, [selectedJob, anonymize]);

  const fetchJobs = async () => {
    try {
      const headers = user?.organization ? { 'X-Organization': user.organization } : {};
      const res = await axios.get(getApiUrl('/api/jobs'), { headers });
      const jobList = res.data || [];
      setJobs(jobList);
      if (jobList.length > 0 && !selectedJob) {
        setSelectedJob(jobList[0]);
      }
    } catch (err) {
      console.error('Failed to load jobs:', err);
    }
  };

  const fetchCandidates = async (jobId, isAnonymized) => {
    setLoadingCandidates(true);
    try {
      const res = await axios.get(getApiUrl(`/api/screening/jobs/${jobId}/candidates?anonymize=${isAnonymized}`));
      setCandidates(res.data.candidates || []);
    } catch (err) {
      console.error('Failed to fetch candidates:', err);
    } finally {
      setLoadingCandidates(false);
    }
  };

  const handleToggleShortlist = async (candidateId) => {
    try {
      const res = await axios.post(getApiUrl(`/api/screening/candidates/${candidateId}/shortlist`));
      setCandidates((prev) =>
        prev.map((c) => (c.candidate_id === candidateId ? { ...c, shortlisted: res.data.shortlisted } : c))
      );
    } catch (err) {
      console.error('Shortlist toggle failed:', err);
    }
  };

  const handleToggleCompareSelect = (candidateId) => {
    setSelectedCompareIds((prev) => {
      if (prev.includes(candidateId)) return prev.filter((id) => id !== candidateId);
      if (prev.length >= 4) return prev;
      return [...prev, candidateId];
    });
  };

  const handleOpenCompare = async () => {
    if (selectedCompareIds.length < 2) return;
    try {
      const res = await axios.post(getApiUrl('/api/screening/compare'), {
        candidate_ids: selectedCompareIds
      });
      setCompareCandidatesList(res.data.candidates || []);
      setIsCompareOpen(true);
    } catch (err) {
      console.error('Compare fetch failed:', err);
    }
  };

  const handleExportCsv = () => {
    if (!selectedJob?.id) return;
    window.open(getApiUrl(`/api/screening/jobs/${selectedJob.id}/export/csv`), '_blank');
  };

  const handleExportPdf = () => {
    if (!selectedJob?.id) return;
    window.open(getApiUrl(`/api/screening/jobs/${selectedJob.id}/export/pdf`), '_blank');
  };

  // Real DB-derived pipeline counts
  const totalApplicants = candidates.length;
  const shortlistedCount = candidates.filter((c) => c.shortlisted || c.pipeline_stage === 'Shortlisted').length;
  const interviewCount = candidates.filter((c) => c.pipeline_stage === 'Interview').length;
  const offerCount = candidates.filter((c) => ['Offer', 'Hired'].includes(c.pipeline_stage)).length;

  const pipelineFunnel = [
    { stage: 'Applied', count: totalApplicants },
    { stage: 'Screening', count: candidates.filter((c) => c.pipeline_stage === 'Screening').length },
    { stage: 'Shortlisted', count: shortlistedCount },
    { stage: 'Interview', count: interviewCount },
    { stage: 'Offer/Hired', count: offerCount },
  ];

  const navItems = [
    { id: 'overview', label: 'Overview', icon: LayoutDashboard },
    { id: 'ranking', label: `Candidate Pool (${totalApplicants})`, icon: Users },
    { id: 'analytics', label: 'Analytics', icon: BarChart3 },
    { id: 'ml', label: 'Model Lab', icon: Cpu },
  ];

  return (
    <div className="max-w-[1440px] mx-auto px-4 sm:px-6 lg:px-8 py-6">
      <div className="flex flex-col lg:flex-row gap-6">
        {/* Desktop Left Sidebar */}
        <aside className="hidden lg:flex flex-col w-60 flex-shrink-0 bg-white border border-slate-200 rounded-2xl p-3 h-fit sticky top-20 shadow-sm">
          <div className="px-3 py-2 mb-2 border-b border-slate-100">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Recruiter Menu
            </span>
          </div>
          <nav aria-label="Recruiter sidebar" className="space-y-1">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setActiveTab(item.id)}
                  className={`w-full flex items-center gap-2.5 px-3 py-2.5 rounded-xl text-xs font-semibold transition-colors text-left ${
                    active
                      ? 'bg-blue-600 text-white shadow-sm'
                      : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
                  }`}
                >
                  <Icon className="w-4 h-4 flex-shrink-0" />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>
        </aside>

        {/* Main Content */}
        <div className="flex-1 min-w-0 space-y-6">
          {/* Job Requisitions Bar */}
          <JobOpeningsManager
            jobs={jobs}
            selectedJob={selectedJob}
            onSelectJob={(j) => setSelectedJob(j)}
            onJobCreated={(newJob) => {
              fetchJobs();
              setSelectedJob(newJob);
            }}
          />

          {/* Mobile/Tablet Navigation */}
          <nav aria-label="Recruiter mobile sections" className="flex lg:hidden items-center gap-1.5 overflow-x-auto pb-2 border-b border-slate-200 max-w-full">
            {navItems.map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setActiveTab(item.id)}
                  className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold whitespace-nowrap min-h-[40px] flex-shrink-0 ${
                    activeTab === item.id
                      ? 'bg-blue-600 text-white'
                      : 'bg-white border border-slate-200 text-slate-600'
                  }`}
                >
                  <Icon className="w-3.5 h-3.5 flex-shrink-0" />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>

          {selectedJob ? (
            <div className="space-y-6">
              {/* Active Requisition Header */}
              <div className="p-5 sm:p-6 rounded-2xl bg-white border border-slate-200 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <h1 className="text-lg sm:text-xl font-bold text-slate-900 truncate">{selectedJob.title}</h1>
                    <span className="text-[11px] font-semibold text-blue-700 bg-blue-50 px-2.5 py-0.5 rounded-full border border-blue-200 flex-shrink-0">
                      {selectedJob.seniority}
                    </span>
                  </div>
                  <p className="text-xs text-slate-600 mt-1 max-w-2xl line-clamp-2">
                    {selectedJob.description || 'Active job requisition.'}
                  </p>
                </div>

                <button
                  type="button"
                  onClick={() => setIsBatchUploadOpen(true)}
                  className="w-full sm:w-auto px-4 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-semibold text-xs flex items-center justify-center gap-2 whitespace-nowrap transition-colors min-h-[44px] shadow-sm"
                >
                  <UploadCloud className="w-4 h-4 flex-shrink-0" />
                  <span>Upload Resumes</span>
                </button>
              </div>

              <AnimatePresence mode="wait">
                <motion.div
                  key={activeTab}
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -6 }}
                  transition={{ duration: 0.15 }}
                >
                  {activeTab === 'overview' && (
                    <div className="space-y-6">
                      {/* Real DB KPI Cards */}
                      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                        <div className="p-5 rounded-2xl bg-white border border-slate-200 shadow-sm">
                          <div className="flex items-center justify-between mb-2">
                            <span className="text-xs font-medium text-slate-500">Active Openings</span>
                            <Briefcase className="w-4 h-4 text-blue-600" />
                          </div>
                          <span className="text-2xl font-bold text-slate-900">{jobs.length}</span>
                        </div>
                        <div className="p-5 rounded-2xl bg-white border border-slate-200 shadow-sm">
                          <div className="flex items-center justify-between mb-2">
                            <span className="text-xs font-medium text-slate-500">Applicants (Selected Job)</span>
                            <Users className="w-4 h-4 text-blue-600" />
                          </div>
                          <span className="text-2xl font-bold text-slate-900">{totalApplicants}</span>
                        </div>
                        <div className="p-5 rounded-2xl bg-white border border-slate-200 shadow-sm">
                          <div className="flex items-center justify-between mb-2">
                            <span className="text-xs font-medium text-slate-500">Shortlisted</span>
                            <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                          </div>
                          <span className="text-2xl font-bold text-slate-900">{shortlistedCount}</span>
                        </div>
                        <div className="p-5 rounded-2xl bg-white border border-slate-200 shadow-sm">
                          <div className="flex items-center justify-between mb-2">
                            <span className="text-xs font-medium text-slate-500">Interview Stage</span>
                            <Calendar className="w-4 h-4 text-indigo-600" />
                          </div>
                          <span className="text-2xl font-bold text-slate-900">{interviewCount}</span>
                        </div>
                      </div>

                      {/* Real Pipeline Funnel Chart */}
                      <div className="p-6 rounded-2xl bg-white border border-slate-200 shadow-sm">
                        <div className="flex items-center justify-between mb-4">
                          <div>
                            <h2 className="text-sm font-bold text-slate-900">Recruitment Pipeline Progress</h2>
                            <p className="text-xs text-slate-500">Live stage counts for {selectedJob.title}</p>
                          </div>
                          <button
                            type="button"
                            onClick={() => setActiveTab('ranking')}
                            className="text-xs font-semibold text-blue-600 hover:text-blue-700"
                          >
                            View Candidate Pool →
                          </button>
                        </div>
                        <div className="h-56 w-full">
                          <ResponsiveContainer width="100%" height="100%">
                            <BarChart data={pipelineFunnel} margin={{ top: 5, right: 15, left: -15, bottom: 5 }}>
                              <XAxis dataKey="stage" tick={{ fontSize: 12, fill: '#475569' }} />
                              <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748b' }} />
                              <Tooltip />
                              <Bar dataKey="count" fill="#2563eb" radius={[6, 6, 0, 0]} />
                            </BarChart>
                          </ResponsiveContainer>
                        </div>
                      </div>
                    </div>
                  )}

                  {activeTab === 'ranking' && (
                    loadingCandidates ? (
                      <div className="p-16 text-center text-slate-500 flex flex-col items-center justify-center gap-3 bg-white rounded-2xl border border-slate-200">
                        <Loader2 className="w-6 h-6 animate-spin text-blue-600" />
                        <span className="text-sm">Ranking candidates against job rubric...</span>
                      </div>
                    ) : (
                      <CandidateRankingTable
                        candidates={candidates}
                        jobId={selectedJob.id}
                        anonymize={anonymize}
                        onToggleAnonymize={() => setAnonymize(!anonymize)}
                        onSelectCandidate={(c) => setSelectedCandidate(c)}
                        onToggleShortlist={handleToggleShortlist}
                        selectedCompareIds={selectedCompareIds}
                        onToggleCompareSelect={handleToggleCompareSelect}
                        onOpenCompare={handleOpenCompare}
                        onExportCsv={handleExportCsv}
                        onExportPdf={handleExportPdf}
                      />
                    )
                  )}

                  {activeTab === 'analytics' && <RecruiterAnalyticsView jobId={selectedJob.id} />}
                  {activeTab === 'ml' && <MLEvaluationView />}
                </motion.div>
              </AnimatePresence>
            </div>
          ) : (
            <div className="p-8 sm:p-16 text-center rounded-2xl bg-white border border-slate-200 shadow-sm">
              <Briefcase className="w-12 h-12 text-blue-600 mx-auto mb-4" />
              <h2 className="text-base sm:text-lg font-bold text-slate-900">No Job Requisition Selected</h2>
              <p className="text-xs text-slate-600 max-w-md mx-auto mt-1">
                Create or select a job opening above to upload candidate resumes, evaluate rankings, and manage your pipeline.
              </p>
            </div>
          )}
        </div>
      </div>

      {/* Modals */}
      <BatchUploadModal
        isOpen={isBatchUploadOpen}
        job={selectedJob}
        onClose={() => setIsBatchUploadOpen(false)}
        onBatchCompleted={() => {
          fetchJobs();
          if (selectedJob?.id) fetchCandidates(selectedJob.id, anonymize);
        }}
      />

      <CandidateDetailModal
        candidate={selectedCandidate}
        jobId={selectedJob?.id}
        onClose={() => setSelectedCandidate(null)}
        onCandidateUpdated={() => {
          if (selectedJob?.id) fetchCandidates(selectedJob.id, anonymize);
        }}
      />

      {isCompareOpen && (
        <CandidateCompareModal
          candidates={compareCandidatesList}
          onClose={() => setIsCompareOpen(false)}
        />
      )}
    </div>
  );
}
