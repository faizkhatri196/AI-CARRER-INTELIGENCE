import React, { useState } from 'react';
import {
  Briefcase, UserCheck, Compass, LogOut, Menu, X
} from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';

export default function Navbar({ user, mode, onModeChange, onLogout, onOpenAuth }) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const handleMobileModeSelect = (newMode) => {
    onModeChange && onModeChange(newMode);
    setMobileMenuOpen(false);
  };

  const handleMobileAuth = (authMode) => {
    setMobileMenuOpen(false);
    onOpenAuth && onOpenAuth(authMode);
  };

  const handleMobileLogout = () => {
    setMobileMenuOpen(false);
    onLogout && onLogout();
  };

  return (
    <header className="border-b border-slate-200 bg-white/95 backdrop-blur-sm sticky top-0 z-50">
      <div className="max-w-[1440px] mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between h-16">
          {/* Brand */}
          <button
            type="button"
            onClick={() => onModeChange && onModeChange('candidate')}
            className="flex items-center gap-2.5 text-left rounded-lg py-1"
          >
            <div className="w-8 h-8 rounded-lg bg-blue-600 flex items-center justify-center text-white flex-shrink-0 shadow-sm">
              <Compass className="w-4 h-4" />
            </div>
            <div>
              <span className="font-bold text-base sm:text-lg tracking-tight text-slate-900 block leading-none">
                CareerLens
              </span>
              <span className="text-[11px] text-slate-500 hidden sm:block mt-0.5">
                Career Intelligence &amp; Talent Screening
              </span>
            </div>
          </button>

          {/* Desktop Workspace Switcher */}
          {user && (
            <nav aria-label="Workspace mode" className="hidden md:flex items-center bg-slate-100 border border-slate-200 p-1 rounded-xl">
              <button
                type="button"
                onClick={() => onModeChange('candidate')}
                className={`flex items-center gap-2 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                  mode === 'candidate'
                    ? 'bg-white text-blue-600 shadow-sm'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <UserCheck className="w-3.5 h-3.5" />
                <span>Candidate Workspace</span>
              </button>

              <button
                type="button"
                onClick={() => onModeChange('recruiter')}
                className={`flex items-center gap-2 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                  mode === 'recruiter'
                    ? 'bg-white text-blue-600 shadow-sm'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <Briefcase className="w-3.5 h-3.5" />
                <span>Recruiter Workspace</span>
              </button>
            </nav>
          )}

          {/* Desktop Account Controls */}
          <div className="hidden md:flex items-center gap-3">
            {user ? (
              <div className="flex items-center gap-3">
                <div className="flex flex-col text-right">
                  <span className="text-xs font-semibold text-slate-900">{user.name}</span>
                  <span className="text-[11px] text-slate-500 capitalize">
                    {user.role || 'Member'} · {user.organization || 'Workspace'}
                  </span>
                </div>
                <div className="w-8 h-8 rounded-full bg-blue-50 border border-blue-200 flex items-center justify-center text-xs font-bold text-blue-700 uppercase">
                  {user.name ? user.name[0] : 'U'}
                </div>
                <button
                  type="button"
                  onClick={onLogout}
                  title="Sign out"
                  aria-label="Sign out"
                  className="p-2 text-slate-500 hover:text-rose-600 hover:bg-rose-50 rounded-lg transition-colors"
                >
                  <LogOut className="w-4 h-4" />
                </button>
              </div>
            ) : (
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => onOpenAuth('login')}
                  className="px-3.5 py-2 text-xs font-semibold text-slate-700 hover:text-slate-900 transition-colors rounded-lg"
                >
                  Sign In
                </button>
                <button
                  type="button"
                  onClick={() => onOpenAuth('register')}
                  className="px-4 py-2 text-xs font-semibold text-white bg-blue-600 hover:bg-blue-700 rounded-lg transition-colors shadow-sm"
                >
                  Get Started
                </button>
              </div>
            )}
          </div>

          {/* Mobile Hamburger Button */}
          <div className="flex md:hidden items-center gap-2">
            {user && (
              <span className="text-[11px] font-semibold capitalize px-2.5 py-1 rounded-md bg-slate-100 text-slate-700 border border-slate-200">
                {mode === 'recruiter' ? 'Recruiter' : 'Candidate'}
              </span>
            )}
            <button
              type="button"
              onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
              className="p-2 rounded-lg text-slate-700 hover:text-slate-900 bg-slate-100 border border-slate-200 min-h-[44px] min-w-[44px] flex items-center justify-center"
              aria-label="Toggle navigation menu"
              aria-expanded={mobileMenuOpen}
            >
              {mobileMenuOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
            </button>
          </div>
        </div>
      </div>

      {/* Mobile Drawer */}
      <AnimatePresence>
        {mobileMenuOpen && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            transition={{ duration: 0.18 }}
            className="md:hidden border-t border-slate-200 bg-white px-4 pt-3 pb-5 space-y-4 overflow-hidden shadow-lg"
          >
            {user ? (
              <div className="space-y-4">
                <div className="flex items-center gap-3 p-3 rounded-xl bg-slate-50 border border-slate-200">
                  <div className="w-10 h-10 rounded-full bg-blue-100 border border-blue-200 flex items-center justify-center text-sm font-bold text-blue-700 uppercase flex-shrink-0">
                    {user.name ? user.name[0] : 'U'}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="text-sm font-semibold text-slate-900 truncate">{user.name}</div>
                    <div className="text-xs text-slate-500 truncate capitalize">{user.role || 'Member'} · {user.organization || 'Workspace'}</div>
                  </div>
                </div>

                <div className="space-y-2">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 block px-1">
                    Workspace
                  </span>
                  <div className="grid grid-cols-1 gap-2">
                    <button
                      type="button"
                      onClick={() => handleMobileModeSelect('candidate')}
                      className={`flex items-center gap-3 p-3 rounded-xl border text-left text-xs font-semibold min-h-[44px] ${
                        mode === 'candidate'
                          ? 'bg-blue-50 border-blue-600 text-blue-700'
                          : 'bg-white border-slate-200 text-slate-700'
                      }`}
                    >
                      <UserCheck className="w-4 h-4 flex-shrink-0" />
                      <span>Candidate Workspace</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => handleMobileModeSelect('recruiter')}
                      className={`flex items-center gap-3 p-3 rounded-xl border text-left text-xs font-semibold min-h-[44px] ${
                        mode === 'recruiter'
                          ? 'bg-blue-50 border-blue-600 text-blue-700'
                          : 'bg-white border-slate-200 text-slate-700'
                      }`}
                    >
                      <Briefcase className="w-4 h-4 flex-shrink-0" />
                      <span>Recruiter Workspace</span>
                    </button>
                  </div>
                </div>

                <button
                  type="button"
                  onClick={handleMobileLogout}
                  className="w-full flex items-center justify-center gap-2 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs font-semibold min-h-[44px]"
                >
                  <LogOut className="w-4 h-4" />
                  <span>Sign Out</span>
                </button>
              </div>
            ) : (
              <div className="space-y-2.5 pt-1">
                <button
                  type="button"
                  onClick={() => handleMobileAuth('login')}
                  className="w-full py-3 rounded-xl bg-slate-100 border border-slate-200 text-sm font-semibold text-slate-800 min-h-[44px]"
                >
                  Sign In
                </button>
                <button
                  type="button"
                  onClick={() => handleMobileAuth('register')}
                  className="w-full py-3 rounded-xl bg-blue-600 hover:bg-blue-700 text-sm font-semibold text-white min-h-[44px]"
                >
                  Get Started
                </button>
              </div>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </header>
  );
}
