import React from 'react';
import {
  ArrowRight, ShieldCheck, Briefcase, FileText, BarChart3, Compass
} from 'lucide-react';

export default function LandingPage({ onSelectExperience }) {
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 flex flex-col overflow-x-hidden">
      {/* Hero Section */}
      <section className="pt-12 sm:pt-20 pb-14 sm:pb-24 px-4 sm:px-6 lg:px-8">
        <div className="max-w-5xl mx-auto text-center">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white border border-slate-200 text-slate-700 text-xs font-medium mb-6 shadow-sm">
            <Compass className="w-3.5 h-3.5 text-blue-600 flex-shrink-0" />
            <span>Career Intelligence &amp; Talent Screening</span>
          </div>

          <h1 className="text-3xl sm:text-5xl lg:text-6xl font-bold tracking-tight text-slate-900 leading-[1.15]">
            Clearer Career Insights.
            <span className="block text-blue-600 mt-1">
              Evidence-Based Hiring.
            </span>
          </h1>

          <p className="mt-5 sm:mt-6 text-sm sm:text-lg text-slate-600 max-w-2xl mx-auto leading-relaxed">
            Parse resumes into structured skills and experience, compare profiles against real job descriptions, search live job feeds, and manage recruitment pipelines with transparent scoring.
          </p>

          {/* Dual Workspace Entry Cards */}
          <div className="mt-10 sm:mt-12 grid grid-cols-1 md:grid-cols-2 gap-5 max-w-3xl mx-auto text-left">
            <button
              type="button"
              onClick={() => onSelectExperience('candidate')}
              className="group p-6 rounded-2xl bg-white border border-slate-200 hover:border-blue-500 shadow-sm hover:shadow-md transition-all text-left flex flex-col justify-between"
            >
              <div>
                <div className="w-10 h-10 rounded-xl bg-blue-50 border border-blue-100 flex items-center justify-center text-blue-600 mb-4">
                  <FileText className="w-5 h-5" />
                </div>
                <span className="text-[11px] font-semibold uppercase tracking-wider text-blue-600">
                  For Candidates
                </span>
                <h2 className="text-lg sm:text-xl font-bold text-slate-900 mt-1.5">
                  Candidate Career Workspace
                </h2>
                <p className="text-xs sm:text-sm text-slate-600 mt-2 leading-relaxed">
                  Upload a PDF, DOCX, or TXT resume to extract skills with provenance, inspect skill gaps, search live jobs, and track applications.
                </p>
              </div>
              <div className="mt-5 flex items-center text-xs font-semibold text-blue-600 min-h-[36px]">
                <span>Open Candidate Workspace</span>
                <ArrowRight className="w-4 h-4 ml-1.5 group-hover:translate-x-1 transition-transform" />
              </div>
            </button>

            <button
              type="button"
              onClick={() => onSelectExperience('recruiter')}
              className="group p-6 rounded-2xl bg-white border border-slate-200 hover:border-blue-500 shadow-sm hover:shadow-md transition-all text-left flex flex-col justify-between"
            >
              <div>
                <div className="w-10 h-10 rounded-xl bg-blue-50 border border-blue-100 flex items-center justify-center text-blue-600 mb-4">
                  <Briefcase className="w-5 h-5" />
                </div>
                <span className="text-[11px] font-semibold uppercase tracking-wider text-blue-600">
                  For HR &amp; Recruiting Teams
                </span>
                <h2 className="text-lg sm:text-xl font-bold text-slate-900 mt-1.5">
                  Recruiter Screening Workspace
                </h2>
                <p className="text-xs sm:text-sm text-slate-600 mt-2 leading-relaxed">
                  Create job requisitions, ingest resume batches, rank applicants with mandatory-skill checks, and manage interview pipelines.
                </p>
              </div>
              <div className="mt-5 flex items-center text-xs font-semibold text-blue-600 min-h-[36px]">
                <span>Open Recruiter Workspace</span>
                <ArrowRight className="w-4 h-4 ml-1.5 group-hover:translate-x-1 transition-transform" />
              </div>
            </button>
          </div>
        </div>
      </section>

      {/* Core Capabilities */}
      <section className="py-12 sm:py-16 border-t border-slate-200 bg-white">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center max-w-2xl mx-auto mb-10">
            <h2 className="text-xl sm:text-2xl font-bold text-slate-900">
              Built Around Verifiable Resume &amp; Job Evidence
            </h2>
            <p className="text-xs sm:text-sm text-slate-600 mt-2">
              Every compatibility score and skill gap traces back to extracted text and explicit requirements.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            <div className="p-5 sm:p-6 rounded-2xl bg-slate-50 border border-slate-200">
              <div className="w-9 h-9 rounded-lg bg-blue-50 border border-blue-100 flex items-center justify-center text-blue-600 mb-3.5">
                <FileText className="w-4 h-4" />
              </div>
              <h3 className="text-sm sm:text-base font-semibold text-slate-900">Structured Extraction &amp; Verification</h3>
              <p className="text-xs text-slate-600 mt-2 leading-relaxed">
                Parses PDF, DOCX, and TXT resumes with provenance metadata and allows candidates to edit and verify extracted fields.
              </p>
            </div>

            <div className="p-5 sm:p-6 rounded-2xl bg-slate-50 border border-slate-200">
              <div className="w-9 h-9 rounded-lg bg-blue-50 border border-blue-100 flex items-center justify-center text-blue-600 mb-3.5">
                <BarChart3 className="w-4 h-4" />
              </div>
              <h3 className="text-sm sm:text-base font-semibold text-slate-900">Mandatory-Skill Gated Matching</h3>
              <p className="text-xs text-slate-600 mt-2 leading-relaxed">
                Evaluates mandatory skills, experience alignment, and TF-IDF relevance separately so missing requirements are never masked.
              </p>
            </div>

            <div className="p-5 sm:p-6 rounded-2xl bg-slate-50 border border-slate-200">
              <div className="w-9 h-9 rounded-lg bg-blue-50 border border-blue-100 flex items-center justify-center text-blue-600 mb-3.5">
                <ShieldCheck className="w-4 h-4" />
              </div>
              <h3 className="text-sm sm:text-base font-semibold text-slate-900">Audit-Logged HR Pipelines</h3>
              <p className="text-xs text-slate-600 mt-2 leading-relaxed">
                Supports organization-scoped requisitions, anonymized fair screening, interview scheduling, and human recruiter overrides.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="mt-auto border-t border-slate-200 bg-slate-50 py-6 text-center text-xs text-slate-500 px-4">
        <p>CareerLens · Career Intelligence &amp; Talent Screening</p>
      </footer>
    </div>
  );
}
