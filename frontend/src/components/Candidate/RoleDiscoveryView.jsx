import React, { useState, useEffect } from 'react';
import axios from 'axios';
import { getApiUrl } from '../../utils/api';
import {
  Compass, AlertCircle, Loader2, ExternalLink, Search,
  RefreshCw, Bookmark, CheckCircle2, Trash2
} from 'lucide-react';

const APP_STATUSES = ['Saved', 'Applied', 'Assessment', 'Interview', 'Offer', 'Rejected', 'Withdrawn'];

export default function RoleDiscoveryView({ profile }) {
  const [subTab, setSubTab] = useState('live'); // 'live' | 'roles' | 'tracker'
  const [roles, setRoles] = useState([]);
  const [liveJobs, setLiveJobs] = useState([]);
  const [sources, setSources] = useState([]);
  const [fetchedAt, setFetchedAt] = useState('');
  const [applications, setApplications] = useState([]);
  const [query, setQuery] = useState(profile?.recommended_role || '');
  const [locationFilter, setLocationFilter] = useState('');
  const [remoteOnly, setRemoteOnly] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [savedToast, setSavedToast] = useState('');

  useEffect(() => {
    if (profile && profile.user_id) {
      fetchLiveJobs(false);
      fetchRoles();
      fetchApplications();
    }
  }, [profile]);

  const fetchLiveJobs = async (refresh = false) => {
    setLoading(true);
    setError('');
    try {
      const params = new URLSearchParams();
      if (query) params.set('q', query);
      if (locationFilter) params.set('location', locationFilter);
      if (remoteOnly) params.set('remote', 'true');
      if (refresh) params.set('refresh', 'true');
      const res = await axios.get(getApiUrl(`/api/market/jobs?${params.toString()}`));
      setLiveJobs(res.data?.jobs || []);
      setSources(res.data?.sources || []);
      setFetchedAt(res.data?.fetched_at || '');
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not load live job listings. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const fetchRoles = async () => {
    try {
      const res = await axios.get(getApiUrl(`/api/candidates/discover-roles/${profile.user_id}`));
      setRoles(res.data.recommended_roles || []);
    } catch {
      setRoles([]);
    }
  };

  const fetchApplications = async () => {
    try {
      const res = await axios.get(getApiUrl(`/api/candidates/applications/${profile.user_id}`));
      setApplications(res.data?.applications || []);
    } catch {
      setApplications([]);
    }
  };

  const handleSaveJob = async (job, status = 'Saved') => {
    try {
      await axios.post(getApiUrl('/api/candidates/applications'), {
        user_id: profile.user_id,
        title: job.title,
        company: job.company,
        location: job.location,
        original_url: job.original_url,
        source: job.source,
        status
      });
      setSavedToast(`Saved "${job.title}" to Application Tracker.`);
      setTimeout(() => setSavedToast(''), 2500);
      fetchApplications();
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not save job.');
    }
  };

  const handleUpdateAppStatus = async (appId, status) => {
    try {
      await axios.patch(getApiUrl(`/api/candidates/applications/${appId}`), { status });
      setApplications((prev) => prev.map((a) => (a.app_id === appId ? { ...a, status } : a)));
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not update application status.');
    }
  };

  const handleDeleteApp = async (appId) => {
    try {
      await axios.delete(getApiUrl(`/api/candidates/applications/${appId}`));
      setApplications((prev) => prev.filter((a) => a.app_id !== appId));
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not remove application.');
    }
  };

  return (
    <div className="space-y-6">
      {/* Header & Sub-navigation */}
      <div className="p-5 sm:p-6 rounded-2xl bg-[#111827] border border-gray-800 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-lg bg-blue-500/10 border border-blue-500/20 flex items-center justify-center text-blue-400 flex-shrink-0">
            <Compass className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-base sm:text-lg font-bold text-white">Career Recommendations &amp; Live Jobs</h2>
            <p className="text-xs text-gray-400">
              Search real-time public job feeds with source attribution, inspect role alignment, and track applications.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1.5 bg-gray-900 border border-gray-800 p-1 rounded-xl overflow-x-auto">
          {[
            { id: 'live', label: 'Live Jobs' },
            { id: 'roles', label: 'Role Alignment' },
            { id: 'tracker', label: `Applications (${applications.length})` }
          ].map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setSubTab(t.id)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold whitespace-nowrap min-h-[36px] ${
                subTab === t.id ? 'bg-blue-600 text-white' : 'text-gray-400 hover:text-white'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      {savedToast && (
        <div role="status" className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-xs flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 flex-shrink-0" />
          <span>{savedToast}</span>
        </div>
      )}

      {error && (
        <div role="alert" className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 flex-shrink-0 text-rose-400" />
            <span>{error}</span>
          </div>
          <button type="button" onClick={() => fetchLiveJobs(true)} className="px-3 py-1 rounded-lg bg-rose-500/20 text-rose-200 font-semibold">
            Retry
          </button>
        </div>
      )}

      {subTab === 'live' && (
        <div className="space-y-4">
          {/* Search Filters */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              fetchLiveJobs(false);
            }}
            className="p-4 rounded-2xl bg-[#111827] border border-gray-800 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 items-center"
          >
            <div className="lg:col-span-2 relative">
              <Search className="w-4 h-4 text-gray-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Role or skill (e.g. Python, AI Engineer)"
                className="w-full pl-9 pr-3 py-2 rounded-lg bg-gray-900 border border-gray-700 text-xs text-white min-h-[40px]"
              />
            </div>
            <input
              type="text"
              value={locationFilter}
              onChange={(e) => setLocationFilter(e.target.value)}
              placeholder="Location (e.g. India, Remote)"
              className="w-full px-3 py-2 rounded-lg bg-gray-900 border border-gray-700 text-xs text-white min-h-[40px]"
            />
            <label className="flex items-center gap-2 text-xs text-gray-300 cursor-pointer px-2">
              <input
                type="checkbox"
                checked={remoteOnly}
                onChange={(e) => setRemoteOnly(e.target.checked)}
                className="rounded border-gray-700 bg-gray-900"
              />
              <span>Remote only</span>
            </label>
            <div className="flex gap-2">
              <button type="submit" className="flex-1 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold min-h-[40px]">
                Search
              </button>
              <button
                type="button"
                onClick={() => fetchLiveJobs(true)}
                title="Refresh live feed"
                aria-label="Refresh live feed"
                className="px-3 py-2 rounded-lg bg-gray-900 border border-gray-700 text-gray-300 hover:text-white min-h-[40px]"
              >
                <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
              </button>
            </div>
          </form>

          {sources.length > 0 && (
            <div className="text-[11px] text-gray-400 flex flex-wrap items-center justify-between gap-2 px-1">
              <span>Sources: {sources.join(' · ')}</span>
              {fetchedAt && <span>Last fetched: {new Date(fetchedAt).toLocaleString()}</span>}
            </div>
          )}

          {loading ? (
            <div className="p-12 text-center text-gray-400 flex flex-col items-center gap-3">
              <Loader2 className="w-6 h-6 animate-spin text-blue-400" />
              <span className="text-xs">Fetching live job listings...</span>
            </div>
          ) : liveJobs.length === 0 ? (
            <div className="p-8 rounded-2xl bg-[#111827] border border-gray-800 text-center text-xs text-gray-400">
              No job postings matched your current filters. Try broadening your query or location.
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {liveJobs.map((job, idx) => (
                <div key={job.external_id || idx} className="p-5 rounded-2xl bg-[#111827] border border-gray-800 flex flex-col justify-between gap-4">
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <h3 className="text-sm sm:text-base font-bold text-white break-words">{job.title}</h3>
                        <p className="text-xs text-gray-400 mt-0.5">{job.company} · {job.location}</p>
                      </div>
                      <span className="text-[10px] font-medium px-2 py-0.5 rounded bg-gray-900 border border-gray-800 text-gray-300 flex-shrink-0">
                        {job.employment_type || 'Full-time'}
                      </span>
                    </div>
                    {job.salary && (
                      <div className="mt-2 text-xs text-emerald-400 font-medium">
                        Salary: {job.salary}
                      </div>
                    )}
                    {job.skills && job.skills.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 mt-3">
                        {job.skills.slice(0, 6).map((s, i) => (
                          <span key={i} className="px-2 py-0.5 rounded bg-gray-900 border border-gray-800 text-[11px] text-gray-300">
                            {s}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="pt-3 border-t border-gray-800 flex flex-wrap items-center justify-between gap-2 text-[11px]">
                    <span className="text-gray-500">
                      {job.source}{job.published_at ? ` · ${String(job.published_at).slice(0, 10)}` : ''}
                    </span>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => handleSaveJob(job, 'Saved')}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-gray-900 border border-gray-700 hover:border-blue-500 text-gray-200 font-medium"
                      >
                        <Bookmark className="w-3.5 h-3.5" />
                        <span>Save</span>
                      </button>
                      {job.original_url && (
                        <a
                          href={job.original_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-semibold"
                        >
                          <span>Apply</span>
                          <ExternalLink className="w-3 h-3" />
                        </a>
                      )}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {subTab === 'roles' && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {roles.map((r, i) => (
            <div key={i} className="p-5 rounded-2xl bg-[#111827] border border-gray-800 flex flex-col justify-between">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="text-sm sm:text-base font-bold text-white break-words">{r.role_title}</h3>
                    <span className="text-xs text-gray-400">{r.industry} · Level: {r.experience_level}</span>
                  </div>
                  <div className="text-right flex-shrink-0">
                    <span className="text-xl font-bold text-blue-400">{r.match_score}</span>
                    <span className="text-xs text-gray-500 block">/ 100</span>
                  </div>
                </div>

                {r.salary_range_usd && (
                  <div className="mt-2 text-xs text-emerald-400">
                    Dataset Salary Range: ${r.salary_range_usd} USD
                  </div>
                )}

                <div className="mt-4 space-y-2 text-[11px]">
                  <div>
                    <span className="text-gray-400 font-medium">Skills Present:</span>
                    <div className="flex flex-wrap gap-1 mt-1">
                      {(r.skills_present || []).map((s, idx) => (
                        <span key={idx} className="bg-emerald-500/10 text-emerald-300 border border-emerald-500/20 px-2 py-0.5 rounded">
                          {s}
                        </span>
                      ))}
                    </div>
                  </div>
                  {(r.missing_skills || []).length > 0 && (
                    <div>
                      <span className="text-gray-400 font-medium">Missing Skills:</span>
                      <div className="flex flex-wrap gap-1 mt-1">
                        {r.missing_skills.map((s, idx) => (
                          <span key={idx} className="bg-amber-500/10 text-amber-300 border border-amber-500/20 px-2 py-0.5 rounded">
                            {s}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {subTab === 'tracker' && (
        <div className="p-5 sm:p-6 rounded-2xl bg-[#111827] border border-gray-800 space-y-3">
          <h3 className="text-sm font-bold text-white">Saved &amp; Applied Jobs</h3>
          {applications.length === 0 ? (
            <p className="text-xs text-gray-400">No saved applications yet. Save any job from Live Jobs to track it here.</p>
          ) : (
            <div className="space-y-2.5">
              {applications.map((app) => (
                <div key={app.app_id} className="p-3.5 rounded-xl bg-gray-900 border border-gray-800 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="text-sm font-semibold text-white truncate">{app.title}</div>
                    <div className="text-xs text-gray-400 truncate">{app.company} · {app.location} · {app.source}</div>
                  </div>
                  <div className="flex items-center gap-2 flex-shrink-0">
                    <select
                      value={app.status}
                      onChange={(e) => handleUpdateAppStatus(app.app_id, e.target.value)}
                      aria-label={`Status for ${app.title}`}
                      className="px-2.5 py-1.5 rounded-lg bg-gray-800 border border-gray-700 text-xs text-white"
                    >
                      {APP_STATUSES.map((s) => (
                        <option key={s} value={s}>{s}</option>
                      ))}
                    </select>
                    {app.original_url && (
                      <a href={app.original_url} target="_blank" rel="noopener noreferrer" className="p-1.5 rounded-lg bg-gray-800 text-gray-300 hover:text-white" aria-label="Open job link">
                        <ExternalLink className="w-3.5 h-3.5" />
                      </a>
                    )}
                    <button type="button" onClick={() => handleDeleteApp(app.app_id)} className="p-1.5 rounded-lg bg-gray-800 text-gray-400 hover:text-rose-400" aria-label="Remove application">
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
