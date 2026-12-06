import React, { useEffect, useState } from 'react';
import {
  CheckCircle2,
  KeyRound,
  Lock,
  Mail,
  ShieldCheck,
  UserPlus,
  LogIn,
  Sparkles,
} from 'lucide-react';
import AvlgiLogo from '../assets/AvlgiLogo';
import { useAuth } from '../context/AuthContext';
import { api } from '../services/api';

export default function AuthPage() {
  const { login } = useAuth();
  const isAwsMode = (import.meta.env.VITE_APP_MODE || 'LOCAL').toUpperCase() === 'AWS';
  const [mode, setMode] = useState('login'); // login | register | verify | forgot
  const [wings, setWings] = useState([]);
  const [error, setError] = useState('');
  const [info, setInfo] = useState('');
  const [demoCode, setDemoCode] = useState('');
  const [submitting, setSubmitting] = useState(false);

  // Login state
  const [loginEmail, setLoginEmail] = useState('');
  const [loginPassword, setLoginPassword] = useState('');

  // Register state
  const [regForm, setRegForm] = useState({
    full_name: '',
    email: '',
    phone: '',
    instagram_id: '',
    facebook_id: '',
    linkedin_id: '',
    occupation: '',
    wing_id: 'WING-01',
    password: '',
  });

  // Verify state
  const [verifyEmail, setVerifyEmail] = useState('');
  const [verifyCode, setVerifyCode] = useState('');

  // Forgot/Reset password state
  const [forgotEmail, setForgotEmail] = useState('');
  const [resetCode, setResetCode] = useState('');
  const [resetNewPw, setResetNewPw] = useState('');
  const [resetStep, setResetStep] = useState(1);

  useEffect(() => {
    api
      .getWings()
      .then((res) => setWings(res.items || []))
      .catch(() => {});
  }, []);

  const clearAlerts = () => {
    setError('');
    setInfo('');
  };

  const handleLogin = async (e) => {
    e.preventDefault();
    clearAlerts();
    setSubmitting(true);
    try {
      await login(loginEmail, loginPassword);
    } catch (err) {
      if (err.code === 'EMAIL_NOT_VERIFIED') {
        setVerifyEmail(loginEmail);
        setMode('verify');
        setError('Your email is not verified yet. Enter your verification code below.');
      } else {
        setError(err.message || 'Login failed');
      }
    } finally {
      setSubmitting(false);
    }
  };

  const quickFillDemo = async (email) => {
    clearAlerts();
    setLoginEmail(email);
    if (isAwsMode) {
      setMode('login');
      setInfo('Email filled. Enter the AWS demo password from your local credentials file to sign in.');
      return;
    }
    setLoginPassword('AvlgiDemo@2026');
    setSubmitting(true);
    try {
      await login(email, 'AvlgiDemo@2026');
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleRegister = async (e) => {
    e.preventDefault();
    clearAlerts();
    if (!regForm.instagram_id.trim() && !regForm.facebook_id.trim()) {
      setError('Please provide either an Instagram ID or a Facebook ID.');
      return;
    }
    setSubmitting(true);
    try {
      const res = await api.register(regForm);
      setVerifyEmail(regForm.email);
      setDemoCode(res.demo_verification_code || '');
      setInfo(res.message);
      setMode('verify');
    } catch (err) {
      setError(err.message || 'Registration failed');
    } finally {
      setSubmitting(false);
    }
  };

  const handleVerify = async (e) => {
    e.preventDefault();
    clearAlerts();
    setSubmitting(true);
    try {
      const res = await api.verifyEmail({ email: verifyEmail, code: verifyCode });
      setInfo(res.message);
      setDemoCode('');
      setMode('login');
      setLoginEmail(verifyEmail);
    } catch (err) {
      setError(err.message || 'Verification failed');
    } finally {
      setSubmitting(false);
    }
  };

  const handleResend = async () => {
    clearAlerts();
    try {
      const res = await api.resendVerification(verifyEmail);
      setDemoCode(res.demo_verification_code || '');
      setInfo('A new verification code has been generated.');
    } catch (err) {
      setError(err.message);
    }
  };

  const handleForgotRequest = async (e) => {
    e.preventDefault();
    clearAlerts();
    setSubmitting(true);
    try {
      const res = await api.forgotPassword(forgotEmail);
      setDemoCode(res.demo_reset_code || '');
      setInfo(res.message);
      setResetStep(2);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleResetConfirm = async (e) => {
    e.preventDefault();
    clearAlerts();
    setSubmitting(true);
    try {
      const res = await api.resetPassword({
        email: forgotEmail,
        code: resetCode,
        new_password: resetNewPw,
      });
      setInfo(res.message);
      setDemoCode('');
      setResetStep(1);
      setMode('login');
      setLoginEmail(forgotEmail);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#FAF8F9] flex flex-col lg:flex-row">
      {/* Left Brand Panel */}
      <div className="lg:w-5/12 bg-plum-800 text-white p-8 lg:p-12 flex flex-col justify-between">
        <div>
          <AvlgiLogo size={42} showText light />
          <div className="mt-10 max-w-md">
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-white/10 text-plum-100 text-xs font-medium">
              <Sparkles className="w-3.5 h-3.5" />
              14 Bengaluru Community Wings
            </span>
            <h1 className="mt-4 text-3xl lg:text-4xl font-bold tracking-tight leading-tight">
              Empowering women across Bengaluru through connected community wings.
            </h1>
            <p className="mt-4 text-sm text-plum-100/90 leading-relaxed">
              Manage wing memberships, approve new volunteers, coordinate community workshops,
              and share calendars securely on a cloud-ready serverless architecture.
            </p>
          </div>
        </div>

        <div className="mt-8 pt-6 border-t border-white/15">
          <p className="text-xs font-semibold uppercase tracking-wider text-plum-200 mb-3">
            {isAwsMode ? 'Seeded Demo Accounts (AWS Cognito)' : 'Quick Demo Sign-In (Local Mode)'}
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-1 gap-2">
            <button
              type="button"
              onClick={() => quickFillDemo('superadmin@avlgi-demo.org')}
              className="text-left px-3.5 py-2.5 rounded-xl bg-white/10 hover:bg-white/20 transition-colors flex items-center justify-between text-xs"
            >
              <div>
                <div className="font-semibold">Super Admin</div>
                <div className="text-plum-200">superadmin@avlgi-demo.org</div>
              </div>
              <span className="px-2 py-0.5 rounded bg-white/15 text-[10px]">All 14 Wings</span>
            </button>
            <button
              type="button"
              onClick={() => quickFillDemo('admin.jayanagar@avlgi-demo.org')}
              className="text-left px-3.5 py-2.5 rounded-xl bg-white/10 hover:bg-white/20 transition-colors flex items-center justify-between text-xs"
            >
              <div>
                <div className="font-semibold">Wing Admin (Jayanagar)</div>
                <div className="text-plum-200">admin.jayanagar@avlgi-demo.org</div>
              </div>
              <span className="px-2 py-0.5 rounded bg-white/15 text-[10px]">WING-01</span>
            </button>
            <button
              type="button"
              onClick={() => quickFillDemo('harini.murthy.1@avlgi-demo.org')}
              className="text-left px-3.5 py-2.5 rounded-xl bg-white/10 hover:bg-white/20 transition-colors flex items-center justify-between text-xs"
            >
              <div>
                <div className="font-semibold">Member (Jayanagar)</div>
                <div className="text-plum-200">harini.murthy.1@avlgi-demo.org</div>
              </div>
              <span className="px-2 py-0.5 rounded bg-white/15 text-[10px]">AVLGI-M-001</span>
            </button>
          </div>
          <p className="mt-2.5 text-[11px] text-plum-200">
            {isAwsMode ? (
              <>
                Click an account above to fill its email, then enter your AWS demo password or register a new member.
              </>
            ) : (
              <>
                Demo password for all seeded accounts:{' '}
                <code className="bg-black/20 px-1.5 py-0.5 rounded">AvlgiDemo@2026</code>
              </>
            )}
          </p>
        </div>
      </div>

      {/* Right Auth Form Panel */}
      <div className="flex-1 flex items-center justify-center p-6 lg:p-12">
        <div className="w-full max-w-lg card-surface p-7 sm:p-9">
          <div className="flex items-center gap-2 border-b border-slate-100 pb-4 mb-6">
            <button
              type="button"
              onClick={() => {
                clearAlerts();
                setMode('login');
              }}
              className={`px-3.5 py-1.5 rounded-lg text-sm font-medium transition-colors ${
                mode === 'login'
                  ? 'bg-plum-700 text-white'
                  : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => {
                clearAlerts();
                setMode('register');
              }}
              className={`px-3.5 py-1.5 rounded-lg text-sm font-medium transition-colors ${
                mode === 'register'
                  ? 'bg-plum-700 text-white'
                  : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              Register Member
            </button>
            <button
              type="button"
              onClick={() => {
                clearAlerts();
                setMode('verify');
              }}
              className={`px-3.5 py-1.5 rounded-lg text-sm font-medium transition-colors ${
                mode === 'verify'
                  ? 'bg-plum-700 text-white'
                  : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              Verify Email
            </button>
          </div>

          {error && (
            <div className="mb-4 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-sm">
              {error}
            </div>
          )}
          {info && (
            <div className="mb-4 p-3 rounded-xl bg-sage-50 border border-sage-100 text-sage-700 text-sm">
              {info}
            </div>
          )}
          {demoCode && (
            <div className="mb-4 p-3 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 text-xs">
              <strong>Local Cognito Mock Code:</strong>{' '}
              <code className="px-1.5 py-0.5 bg-white rounded border border-amber-200 font-bold text-sm">
                {demoCode}
              </code>{' '}
              (In AWS mode, Cognito sends this to your email.)
            </div>
          )}

          {mode === 'login' && (
            <form onSubmit={handleLogin} className="space-y-4">
              <div>
                <h2 className="text-xl font-bold text-slate-900">Welcome back to AVLGI</h2>
                <p className="text-sm text-slate-500 mt-0.5">
                  Sign in with your verified email address.
                </p>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Email Address</label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                  <input
                    type="email"
                    required
                    value={loginEmail}
                    onChange={(e) => setLoginEmail(e.target.value)}
                    placeholder="name@avlgi-demo.org"
                    className="w-full pl-9 pr-3 py-2.5 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-plum-600/20 focus:border-plum-600"
                  />
                </div>
              </div>
              <div>
                <div className="flex items-center justify-between mb-1">
                  <label className="block text-xs font-medium text-slate-700">Password</label>
                  <button
                    type="button"
                    onClick={() => {
                      clearAlerts();
                      setForgotEmail(loginEmail);
                      setMode('forgot');
                    }}
                    className="text-xs font-medium text-plum-700 hover:underline"
                  >
                    Forgot password?
                  </button>
                </div>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                  <input
                    type="password"
                    required
                    value={loginPassword}
                    onChange={(e) => setLoginPassword(e.target.value)}
                    placeholder="••••••••"
                    className="w-full pl-9 pr-3 py-2.5 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-plum-600/20 focus:border-plum-600"
                  />
                </div>
              </div>
              <button
                type="submit"
                disabled={submitting}
                className="w-full py-2.5 px-4 rounded-xl bg-plum-700 hover:bg-plum-800 text-white font-medium text-sm flex items-center justify-center gap-2 transition-colors disabled:opacity-60"
              >
                <LogIn className="w-4 h-4" />
                {submitting ? 'Signing in...' : 'Sign In'}
              </button>
            </form>
          )}

          {mode === 'register' && (
            <form onSubmit={handleRegister} className="space-y-3.5">
              <div>
                <h2 className="text-xl font-bold text-slate-900">Member Registration</h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  Requires email verification and approval by your Wing Admin. Avatar initials are generated automatically.
                </p>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Full Name *</label>
                  <input
                    type="text"
                    required
                    value={regForm.full_name}
                    onChange={(e) => setRegForm({ ...regForm, full_name: e.target.value })}
                    placeholder="e.g. Kavitha Sharma"
                    className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:border-plum-600"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Email (Cognito) *</label>
                  <input
                    type="email"
                    required
                    value={regForm.email}
                    onChange={(e) => setRegForm({ ...regForm, email: e.target.value })}
                    placeholder="kavitha@example.org"
                    className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:border-plum-600"
                  />
                </div>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Phone Number *</label>
                  <input
                    type="tel"
                    required
                    value={regForm.phone}
                    onChange={(e) => setRegForm({ ...regForm, phone: e.target.value })}
                    placeholder="+91-90001-55555"
                    className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:border-plum-600"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Occupation *</label>
                  <input
                    type="text"
                    required
                    value={regForm.occupation}
                    onChange={(e) => setRegForm({ ...regForm, occupation: e.target.value })}
                    placeholder="e.g. Educator, Entrepreneur"
                    className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:border-plum-600"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Assigned Bengaluru Wing *</label>
                <select
                  required
                  value={regForm.wing_id}
                  onChange={(e) => setRegForm({ ...regForm, wing_id: e.target.value })}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm bg-white focus:outline-none focus:border-plum-600"
                >
                  {wings.map((w) => (
                    <option key={w.wing_id} value={w.wing_id}>
                      {w.name} ({w.area})
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    Instagram ID <span className="text-slate-400">(IG or FB required)</span>
                  </label>
                  <input
                    type="text"
                    value={regForm.instagram_id}
                    onChange={(e) => setRegForm({ ...regForm, instagram_id: e.target.value })}
                    placeholder="@kavitha.sharma"
                    className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:border-plum-600"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    Facebook ID <span className="text-slate-400">(IG or FB required)</span>
                  </label>
                  <input
                    type="text"
                    value={regForm.facebook_id}
                    onChange={(e) => setRegForm({ ...regForm, facebook_id: e.target.value })}
                    placeholder="fb.com/kavitha.sharma"
                    className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:border-plum-600"
                  />
                </div>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    LinkedIn ID <span className="text-slate-400">(optional)</span>
                  </label>
                  <input
                    type="text"
                    value={regForm.linkedin_id}
                    onChange={(e) => setRegForm({ ...regForm, linkedin_id: e.target.value })}
                    placeholder="linkedin.com/in/kavitha"
                    className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:border-plum-600"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Password *</label>
                  <input
                    type="password"
                    required
                    minLength={8}
                    value={regForm.password}
                    onChange={(e) => setRegForm({ ...regForm, password: e.target.value })}
                    placeholder="Min 8 characters"
                    className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:border-plum-600"
                  />
                </div>
              </div>
              <button
                type="submit"
                disabled={submitting}
                className="w-full py-2.5 px-4 rounded-xl bg-plum-700 hover:bg-plum-800 text-white font-medium text-sm flex items-center justify-center gap-2 transition-colors disabled:opacity-60"
              >
                <UserPlus className="w-4 h-4" />
                {submitting ? 'Submitting registration...' : 'Register Account'}
              </button>
            </form>
          )}

          {mode === 'verify' && (
            <form onSubmit={handleVerify} className="space-y-4">
              <div>
                <h2 className="text-xl font-bold text-slate-900">Verify Email Address</h2>
                <p className="text-sm text-slate-500 mt-0.5">
                  Enter the 6-digit Cognito verification code to activate your approval request.
                </p>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Email Address</label>
                <input
                  type="email"
                  required
                  value={verifyEmail}
                  onChange={(e) => setVerifyEmail(e.target.value)}
                  className="w-full px-3 py-2.5 rounded-xl border border-slate-200 text-sm focus:outline-none focus:border-plum-600"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Verification Code</label>
                <input
                  type="text"
                  required
                  value={verifyCode}
                  onChange={(e) => setVerifyCode(e.target.value)}
                  placeholder="6-digit code"
                  className="w-full px-3 py-2.5 rounded-xl border border-slate-200 text-sm tracking-widest focus:outline-none focus:border-plum-600"
                />
              </div>
              <div className="flex gap-2">
                <button
                  type="submit"
                  disabled={submitting}
                  className="flex-1 py-2.5 px-4 rounded-xl bg-plum-700 hover:bg-plum-800 text-white font-medium text-sm flex items-center justify-center gap-2"
                >
                  <ShieldCheck className="w-4 h-4" />
                  Verify Email
                </button>
                <button
                  type="button"
                  onClick={handleResend}
                  className="py-2.5 px-4 rounded-xl border border-slate-200 text-slate-700 hover:bg-slate-50 text-sm font-medium"
                >
                  Resend Code
                </button>
              </div>
            </form>
          )}

          {mode === 'forgot' && (
            <div className="space-y-4">
              <div>
                <h2 className="text-xl font-bold text-slate-900">Reset Password</h2>
                <p className="text-sm text-slate-500 mt-0.5">
                  Recover access via email verification code.
                </p>
              </div>
              {resetStep === 1 ? (
                <form onSubmit={handleForgotRequest} className="space-y-4">
                  <div>
                    <label className="block text-xs font-medium text-slate-700 mb-1">Registered Email</label>
                    <input
                      type="email"
                      required
                      value={forgotEmail}
                      onChange={(e) => setForgotEmail(e.target.value)}
                      className="w-full px-3 py-2.5 rounded-xl border border-slate-200 text-sm"
                    />
                  </div>
                  <button
                    type="submit"
                    disabled={submitting}
                    className="w-full py-2.5 px-4 rounded-xl bg-plum-700 hover:bg-plum-800 text-white font-medium text-sm flex items-center justify-center gap-2"
                  >
                    <KeyRound className="w-4 h-4" />
                    Send Reset Code
                  </button>
                </form>
              ) : (
                <form onSubmit={handleResetConfirm} className="space-y-4">
                  <div>
                    <label className="block text-xs font-medium text-slate-700 mb-1">Reset Code</label>
                    <input
                      type="text"
                      required
                      value={resetCode}
                      onChange={(e) => setResetCode(e.target.value)}
                      className="w-full px-3 py-2.5 rounded-xl border border-slate-200 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-700 mb-1">New Password</label>
                    <input
                      type="password"
                      required
                      minLength={8}
                      value={resetNewPw}
                      onChange={(e) => setResetNewPw(e.target.value)}
                      className="w-full px-3 py-2.5 rounded-xl border border-slate-200 text-sm"
                    />
                  </div>
                  <button
                    type="submit"
                    disabled={submitting}
                    className="w-full py-2.5 px-4 rounded-xl bg-plum-700 hover:bg-plum-800 text-white font-medium text-sm flex items-center justify-center gap-2"
                  >
                    <CheckCircle2 className="w-4 h-4" />
                    Confirm New Password
                  </button>
                </form>
              )}
              <button
                type="button"
                onClick={() => {
                  setResetStep(1);
                  setMode('login');
                }}
                className="text-xs text-slate-500 hover:text-slate-800"
              >
                ← Back to sign in
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
