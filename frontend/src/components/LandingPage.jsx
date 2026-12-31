import React from 'react';
import {
  ArrowRight, ShieldCheck, Briefcase, FileText, BarChart3, Compass
} from 'lucide-react';

export default function LandingPage({ onSelectExperience }) {
  return (
    <div className="min-h-screen bg-[#090d16] text-gray-100 flex flex-col overflow-x-hidden">
      {/* Hero Section */}
      <section className="pt-12 sm:pt-20 pb-14 sm:pb-24 px-4 sm:px-6 lg:px-8">
        <div className="max-w-5xl mx-auto text-center">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-gray-900 border border-gray-800 text-gray-300 text-xs font-medium mb-6">
            <Compass className="w-3.5 h-3.5 text-blue-400 flex-shrink-0" />
            <span>Career Intelligence &amp; Talent Screening</span>
          </div>

          <h1 className="text-3xl sm:text-5xl lg:text-6xl font-bold tracking-tight text-white leading-[1.15]">
            Clearer Career Insights.
            <span className="block text-blue-400 mt-1">
              Transparent Candidate Evaluation.
            </span>
          </h1>

          <p className="mt-5 sm:mt-6 text-sm sm:text-lg text-gray-400 max-w-2xl mx-auto leading-relaxed">
            Parse resumes into structured skills and experience, compare your profile against target roles, identify missing competencies, and screen candidate pools with explainable scoring.
          </p>

          {/* Dual Workspace Entry Cards */}
          <div className="mt-10 sm:mt-12 grid grid-cols-1 md:grid-cols-2 gap-5 max-w-3xl mx-auto text-left">
            <button
              type="button"
              onClick={() => onSelectExperience('candidate')}
              className="group p-6 rounded-2xl bg-[#111827] border border-gray-800 hover:border-blue-500/60 transition-colors text-left flex flex-col justify-between"
            >
              <div>
                <div className="w-10 h-10 rounded-lg bg-blue-500/10 border border-blue-500/20 flex items-center justify-center text-blue-400 mb-4">
                  <FileText className="w-5 h-5" />
                </div>
                <span className="text-[11px] font-semibold uppercase tracking-wider text-blue-400">
                  For Candidates
                </span>
                <h2 className="text-lg sm:text-xl font-bold text-white mt-1.5">
                  Career Profile &amp; Resume Analysis
                </h2>
                <p className="text-xs sm:text-sm text-gray-400 mt-2 leading-relaxed">
                  Upload a PDF, DOCX, or TXT resume to extract skills, check job compatibility, inspect skill gaps, and build a targeted learning plan.
                </p>
              </div>
              <div className="mt-5 flex items-center text-xs font-semibold text-blue-400 min-h-[36px]">
                <span>Open Candidate Workspace</span>
                <ArrowRight className="w-4 h-4 ml-1.5 group-hover:translate-x-1 transition-transform" />
              </div>
            </button>

            <button
              type="button"
              onClick={() => onSelectExperience('recruiter')}
              className="group p-6 rounded-2xl bg-[#111827] border border-gray-800 hover:border-blue-500/60 transition-colors text-left flex flex-col justify-between"
            >
              <div>
                <div className="w-10 h-10 rounded-lg bg-blue-500/10 border border-blue-500/20 flex items-center justify-center text-blue-400 mb-4">
                  <Briefcase className="w-5 h-5" />
                </div>
                <span className="text-[11px] font-semibold uppercase tracking-wider text-blue-400">
                  For Hiring Teams
                </span>
                <h2 className="text-lg sm:text-xl font-bold text-white mt-1.5">
                  Recruiter Screening Workspace
                </h2>
                <p className="text-xs sm:text-sm text-gray-400 mt-2 leading-relaxed">
                  Create job openings with configurable weights, upload resume batches, rank applicants transparently, and review anonymized profiles.
                </p>
              </div>
              <div className="mt-5 flex items-center text-xs font-semibold text-blue-400 min-h-[36px]">
                <span>Open Recruiter Workspace</span>
                <ArrowRight className="w-4 h-4 ml-1.5 group-hover:translate-x-1 transition-transform" />
              </div>
            </button>
          </div>
        </div>
      </section>

      {/* Core Capabilities */}
      <section className="py-12 sm:py-16 border-t border-gray-800/80 bg-[#0b101b]">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center max-w-2xl mx-auto mb-10">
            <h2 className="text-xl sm:text-2xl font-bold text-white">
              Built Around Verifiable Resume Data
            </h2>
            <p className="text-xs sm:text-sm text-gray-400 mt-2">
              Every recommendation and score traces back to extracted skills, experience, and job requirements.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            <div className="p-5 sm:p-6 rounded-2xl bg-[#111827] border border-gray-800">
              <div className="w-9 h-9 rounded-lg bg-blue-500/10 border border-blue-500/20 flex items-center justify-center text-blue-400 mb-3.5">
                <FileText className="w-4 h-4" />
              </div>
              <h3 className="text-sm sm:text-base font-semibold text-white">Structured Resume Extraction</h3>
              <p className="text-xs text-gray-400 mt-2 leading-relaxed">
                Parses PDF, DOCX, and TXT resumes using spaCy NER and taxonomy matching to identify explicit and context-inferred skills.
              </p>
            </div>

            <div className="p-5 sm:p-6 rounded-2xl bg-[#111827] border border-gray-800">
              <div className="w-9 h-9 rounded-lg bg-blue-500/10 border border-blue-500/20 flex items-center justify-center text-blue-400 mb-3.5">
                <BarChart3 className="w-4 h-4" />
              </div>
              <h3 className="text-sm sm:text-base font-semibold text-white">Explainable Role Compatibility</h3>
              <p className="text-xs text-gray-400 mt-2 leading-relaxed">
                Combines TF-IDF similarity, skill coverage, experience alignment, and project evidence so you can see exactly why a role matches.
              </p>
            </div>

            <div className="p-5 sm:p-6 rounded-2xl bg-[#111827] border border-gray-800">
              <div className="w-9 h-9 rounded-lg bg-blue-500/10 border border-blue-500/20 flex items-center justify-center text-blue-400 mb-3.5">
                <ShieldCheck className="w-4 h-4" />
              </div>
              <h3 className="text-sm sm:text-base font-semibold text-white">Bias-Aware Screening</h3>
              <p className="text-xs text-gray-400 mt-2 leading-relaxed">
                Supports anonymized candidate review and human score overrides with audit notes for structured, fair hiring decisions.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="mt-auto border-t border-gray-800 py-6 text-center text-xs text-gray-500 px-4">
        <p>CareerLens · Career Intelligence &amp; Talent Screening</p>
      </footer>
    </div>
  );
}
