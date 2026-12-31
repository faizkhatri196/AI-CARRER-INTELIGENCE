import React, { useState, useEffect } from 'react';
import axios from 'axios';
import { getApiUrl } from '../../utils/api';
import {
  UploadCloud, FileText, CheckCircle, AlertCircle, Loader2,
  Sparkles, Compass, Map, Layers, Target, MessageSquare,
  History, RotateCcw
} from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';

import AssessmentScorecard from './AssessmentScorecard';
import CapabilityExplorer from './CapabilityExplorer';
import RoleDiscoveryView from './RoleDiscoveryView';
import JobMatchAnalyzer from './JobMatchAnalyzer';
import LearningRoadmapView from './LearningRoadmapView';
import ResumeStudioView from './ResumeStudioView';
import LinkedInInspectorView from './LinkedInInspectorView';
import CareerChatbotDrawer from './CareerChatbotDrawer';

const MAX_FILE_BYTES = 10 * 1024 * 1024;
const ALLOWED_EXTS = ['.pdf', '.docx', '.doc', '.txt'];

export default function CandidateDashboard({ user }) {
  const [profile, setProfile] = useState(null);
  const [history, setHistory] = useState([]);
  const [loadingProfile, setLoadingProfile] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [file, setFile] = useState(null);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');
  const [activeTab, setActiveTab] = useState('scorecard');

  useEffect(() => {
    if (user && user.user_id) {
      fetchLatestProfile();
      fetchHistory();
    }
  }, [user]);

  const fetchLatestProfile = async () => {
    setLoadingProfile(true);
    try {
      const res = await axios.get(getApiUrl(`/api/candidates/profile/${user.user_id}`));
      setProfile(res.data);
    } catch (err) {
      if (err.response?.status !== 404) {
        setError('Could not load saved profile from the server.');
      }
    } finally {
      setLoadingProfile(false);
    }
  };

  const fetchHistory = async () => {
    try {
      const res = await axios.get(getApiUrl(`/api/candidates/history/${user.user_id}`));
      setHistory(res.data?.history || []);
    } catch {
      setHistory([]);
    }
  };

  const validateAndSelectFile = (selected) => {
    setError('');
    setSuccessMsg('');
    if (!selected) return;

    const lower = selected.name.toLowerCase();
    const hasValidExt = ALLOWED_EXTS.some((ext) => lower.endsWith(ext));
    if (!hasValidExt) {
      setFile(null);
      setError('Unsupported file format. Please upload a PDF, DOCX, or TXT resume.');
      return;
    }
    if (selected.size === 0) {
      setFile(null);
      setError('The selected file is empty.');
      return;
    }
    if (selected.size > MAX_FILE_BYTES) {
      setFile(null);
      setError('File exceeds the 10 MB limit. Please upload a smaller resume.');
      return;
    }
    setFile(selected);
  };

  const handleFileChange = (e) => {
    if (e.target.files && e.target.files[0]) {
      validateAndSelectFile(e.target.files[0]);
    }
  };

  const handleUpload = async () => {
    if (!file || uploading) {
      if (!file) setError('Please select a resume file (.pdf, .docx, or .txt).');
      return;
    }

    setUploading(true);
    setUploadProgress(0);
    setError('');
    setSuccessMsg('');

    const formData = new FormData();
    formData.append('file', file);
    formData.append('user_id', user.user_id);

    try {
      const res = await axios.post(getApiUrl('/api/candidates/upload'), formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
        onUploadProgress: (evt) => {
          if (evt.total) {
            setUploadProgress(Math.round((evt.loaded * 100) / evt.total));
          }
        }
      });
      if (res.data?.profile) {
        setProfile(res.data.profile);
        setActiveTab('scorecard');
        setFile(null);
        setSuccessMsg(`Analyzed "${res.data.profile.filename || 'resume'}" successfully.`);
        fetchHistory();
      } else {
        setError('Unexpected response from the server. Please try again.');
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Resume analysis failed. Please check the file and try again.');
    } finally {
      setUploading(false);
    }
  };

  const handleDeleteProfile = async () => {
    if (!profile || !user?.user_id) return;
    setError('');
    setSuccessMsg('');
    try {
      await axios.delete(getApiUrl(`/api/candidates/profile/${user.user_id}`));
      setProfile(null);
      setSuccessMsg('Latest resume analysis removed.');
      fetchHistory();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to remove profile record.');
    }
  };

  const tabs = [
    { id: 'scorecard', label: 'Dashboard', icon: Target },
    { id: 'capabilities', label: 'Skills & Gaps', icon: Sparkles },
    { id: 'roles', label: 'Live Jobs & Tracker', icon: Compass },
    { id: 'match', label: 'Job Compatibility', icon: Layers },
    { id: 'roadmap', label: 'Career Plan', icon: Map },
    { id: 'studio', label: 'Resume Studio', icon: FileText },
    { id: 'linkedin', label: 'LinkedIn Check', icon: Compass },
    { id: 'chat', label: 'Career Assistant', icon: MessageSquare }
  ];

  return (
    <div className="max-w-[1440px] mx-auto px-4 sm:px-6 lg:px-8 py-6">
      <div className="flex flex-col lg:flex-row gap-6">
        {/* Desktop Left Sidebar (Enterprise SaaS Navigation) */}
        {profile && (
          <aside className="hidden lg:flex flex-col w-60 flex-shrink-0 bg-white border border-slate-200 rounded-2xl p-3 h-fit sticky top-20 shadow-sm">
            <div className="px-3 py-2 mb-2 border-b border-slate-100">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Candidate Menu
              </span>
            </div>
            <nav aria-label="Candidate sidebar" className="space-y-1">
              {tabs.map((tab) => {
                const Icon = tab.icon;
                const active = activeTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setActiveTab(tab.id)}
                    className={`w-full flex items-center gap-2.5 px-3 py-2.5 rounded-xl text-xs font-semibold transition-colors text-left ${
                      active
                        ? 'bg-blue-600 text-white shadow-sm'
                        : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
                    }`}
                  >
                    <Icon className="w-4 h-4 flex-shrink-0" />
                    <span>{tab.label}</span>
                  </button>
                );
              })}
            </nav>
          </aside>
        )}

        {/* Main Content Column */}
        <div className="flex-1 min-w-0 space-y-6">
          {/* Resume Upload Banner */}
          <div className="p-5 sm:p-6 rounded-2xl bg-white border border-slate-200 shadow-sm">
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
              <div>
                <span className="text-[11px] font-semibold uppercase tracking-wider text-blue-600">
                  Candidate Workspace
                </span>
                <h1 className="text-xl sm:text-2xl font-bold text-slate-900 mt-1 break-words">
                  {profile ? `Welcome back, ${profile.name || user.name}` : `Welcome, ${user.name}`}
                </h1>
                <p className="text-xs sm:text-sm text-slate-600 mt-1 max-w-2xl">
                  Upload a resume (PDF, DOCX, or TXT up to 10 MB) to extract structured skills, verify fields, and match against live jobs.
                </p>
              </div>

              <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2.5">
                <label className="w-full sm:w-auto cursor-pointer flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl border border-dashed border-slate-300 bg-slate-50 hover:bg-slate-100 hover:border-blue-500 text-xs font-medium text-slate-700 transition-colors min-h-[44px]">
                  <UploadCloud className="w-4 h-4 text-blue-600 flex-shrink-0" />
                  <span className="truncate max-w-[200px]">
                    {file ? file.name : 'Select Resume (PDF, DOCX, TXT)'}
                  </span>
                  <input
                    type="file"
                    accept=".pdf,.docx,.doc,.txt"
                    onChange={handleFileChange}
                    className="sr-only"
                  />
                </label>

                <button
                  type="button"
                  onClick={handleUpload}
                  disabled={uploading || !file}
                  className="w-full sm:w-auto px-5 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-semibold text-xs flex items-center justify-center gap-2 transition-colors disabled:opacity-50 min-h-[44px] shadow-sm"
                >
                  {uploading ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      <span>{uploadProgress < 100 ? `Uploading ${uploadProgress}%` : 'Analyzing...'}</span>
                    </>
                  ) : (
                    <span>Analyze Resume</span>
                  )}
                </button>
              </div>
            </div>

            {uploading && (
              <div className="mt-4 w-full bg-slate-100 h-1.5 rounded-full overflow-hidden">
                <div
                  className="bg-blue-600 h-full transition-all duration-200"
                  style={{ width: `${Math.max(uploadProgress, 8)}%` }}
                />
              </div>
            )}

            {error && (
              <div role="alert" className="mt-4 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 min-w-0">
                  <AlertCircle className="w-4 h-4 flex-shrink-0 text-rose-600" />
                  <span className="break-words">{error}</span>
                </div>
                {file && (
                  <button
                    type="button"
                    onClick={handleUpload}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-rose-100 hover:bg-rose-200 text-rose-800 font-semibold text-xs"
                  >
                    <RotateCcw className="w-3.5 h-3.5" />
                    <span>Retry</span>
                  </button>
                )}
              </div>
            )}

            {successMsg && (
              <div role="status" className="mt-4 p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs flex items-center gap-2">
                <CheckCircle className="w-4 h-4 flex-shrink-0 text-emerald-600" />
                <span>{successMsg}</span>
              </div>
            )}
          </div>

          {loadingProfile ? (
            <div className="p-12 rounded-2xl bg-white border border-slate-200 text-center text-slate-500 flex flex-col items-center gap-3">
              <Loader2 className="w-6 h-6 animate-spin text-blue-600" />
              <span className="text-sm">Loading your career profile...</span>
            </div>
          ) : profile ? (
            <div className="space-y-6">
              {/* Mobile/Tablet Horizontal Navigation Tabs */}
              <nav aria-label="Candidate mobile sections" className="flex lg:hidden items-center gap-1.5 overflow-x-auto pb-2 border-b border-slate-200 max-w-full">
                {tabs.map((tab) => {
                  const Icon = tab.icon;
                  return (
                    <button
                      key={tab.id}
                      type="button"
                      onClick={() => setActiveTab(tab.id)}
                      className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold whitespace-nowrap transition-colors min-h-[40px] flex-shrink-0 ${
                        activeTab === tab.id
                          ? 'bg-blue-600 text-white'
                          : 'bg-white border border-slate-200 text-slate-600 hover:text-slate-900'
                      }`}
                    >
                      <Icon className="w-3.5 h-3.5 flex-shrink-0" />
                      <span>{tab.label}</span>
                    </button>
                  );
                })}
              </nav>

              <AnimatePresence mode="wait">
                <motion.div
                  key={activeTab}
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -6 }}
                  transition={{ duration: 0.15 }}
                >
                  {activeTab === 'scorecard' && (
                    <AssessmentScorecard
                      profile={profile}
                      history={history}
                      onDeleteProfile={handleDeleteProfile}
                      onProfileUpdated={(updated) => {
                        setProfile(updated);
                        setSuccessMsg('Profile changes verified and matches refreshed.');
                      }}
                    />
                  )}
                  {activeTab === 'capabilities' && <CapabilityExplorer profile={profile} />}
                  {activeTab === 'roles' && <RoleDiscoveryView profile={profile} />}
                  {activeTab === 'match' && <JobMatchAnalyzer profile={profile} />}
                  {activeTab === 'roadmap' && <LearningRoadmapView profile={profile} />}
                  {activeTab === 'studio' && <ResumeStudioView profile={profile} />}
                  {activeTab === 'linkedin' && <LinkedInInspectorView profile={profile} />}
                  {activeTab === 'chat' && <CareerChatbotDrawer profile={profile} />}
                </motion.div>
              </AnimatePresence>
            </div>
          ) : (
            <div className="p-8 sm:p-12 rounded-2xl bg-white border border-slate-200 text-center max-w-2xl mx-auto shadow-sm">
              <div className="w-12 h-12 rounded-xl bg-blue-50 border border-blue-100 flex items-center justify-center text-blue-600 mx-auto mb-4">
                <FileText className="w-6 h-6" />
              </div>
              <h2 className="text-lg font-bold text-slate-900">No Resume Analyzed Yet</h2>
              <p className="text-xs sm:text-sm text-slate-600 mt-2 leading-relaxed">
                Select your resume above to run NLP extraction, skill-gap analysis, job compatibility matching, and live job discovery.
              </p>
              {history.length > 0 && (
                <div className="mt-6 pt-5 border-t border-slate-200 text-left">
                  <div className="flex items-center gap-2 text-xs font-semibold text-slate-700 mb-2">
                    <History className="w-3.5 h-3.5 text-slate-400" />
                    <span>Previous Analyses</span>
                  </div>
                  <div className="space-y-2">
                    {history.slice(0, 3).map((item, idx) => (
                      <div key={idx} className="flex items-center justify-between text-xs p-2.5 rounded-lg bg-slate-50 border border-slate-200 text-slate-700">
                        <span className="truncate font-medium">{item.filename || 'Resume'}</span>
                        <span className="text-slate-500 flex-shrink-0 ml-2">{item.recommended_role || 'Analyzed'}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
