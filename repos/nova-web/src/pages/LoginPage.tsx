import React, { useEffect, useState, useRef } from 'react';
import { Link, useNavigate, useLocation } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useAuthStore } from '@/stores';
import { APIError } from '@/services/api';
import type { LoginFormData, AuthValidationErrors } from '@/types';
import { Copy, Check, ArrowRight, ShieldCheck, Sparkles, Workflow, Radio } from 'lucide-react';

/**
 * Login Page — NOVA Deep Space Edition
 * 深空科技视觉语言：分栏大屏 / SVG 轨道装饰 / 玻璃拟态登录卡
 * 业务逻辑与表单校验保持原样
 */
const LoginPage: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const { t } = useTranslation();
  const { login, isLoading } = useAuthStore();
  const [formData, setFormData] = useState<LoginFormData>({
    email: '',
    password: '',
    rememberMe: false
  });
  const [errors, setErrors] = useState<AuthValidationErrors>({});
  const [showForgotPassword, setShowForgotPassword] = useState(false);
  const [copied, setCopied] = useState(false);
  const forgotPasswordRef = useRef<HTMLDivElement>(null);
  const popupRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    try {
      const raw = localStorage.getItem('auth-flash');
      if (raw) {
        const data = JSON.parse(raw);
        if (data?.message) {
          setErrors(prev => ({ ...prev, general: data.message as string }));
        }
        localStorage.removeItem('auth-flash');
      }
    } catch {}
  }, []);

  useEffect(() => {
    if (!showForgotPassword) return;
    const handleClickOutside = (event: MouseEvent) => {
      if (
        popupRef.current && !popupRef.current.contains(event.target as Node) &&
        forgotPasswordRef.current && !forgotPasswordRef.current.contains(event.target as Node)
      ) {
        setShowForgotPassword(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [showForgotPassword]);

  const handleCopyCommand = async (e: React.MouseEvent<HTMLButtonElement>) => {
    e.preventDefault();
    e.stopPropagation();
    const command = 'docker exec nova-api resetadmin';
    try {
      await navigator.clipboard.writeText(command);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (err) {
      console.error('Failed to copy command:', err);
    }
  };

  const validateForm = (): boolean => {
    const newErrors: AuthValidationErrors = {};
    if (!formData.email) newErrors.email = t('auth.validation.emailOrUsernameRequired');
    if (!formData.password) {
      newErrors.password = t('auth.validation.passwordRequired');
    } else if (formData.password.length < 3) {
      newErrors.password = t('auth.validation.passwordMinLength', { min: 3 });
    }
    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!validateForm()) return;
    setErrors({});
    try {
      await login(formData);
      const from = (location.state as any)?.from?.pathname || '/';
      navigate(from, { replace: true });
    } catch (error) {
      let errorMessage = t('auth.validation.loginFailed');
      if (error instanceof APIError) {
        switch (error.status) {
          case 401: errorMessage = t('auth.validation.invalidCredentials'); break;
          case 422: errorMessage = error.getUserMessage(); break;
          case 0: errorMessage = t('auth.validation.networkError'); break;
          default: errorMessage = error.getUserMessage() || t('auth.validation.serverError');
        }
      } else if (error instanceof Error) {
        errorMessage = error.message;
      }
      setErrors({ general: errorMessage });
    }
  };

  const handleInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const { name, value, type, checked } = e.target;
    setFormData(prev => ({ ...prev, [name]: type === 'checkbox' ? checked : value }));
    if (errors[name as keyof AuthValidationErrors]) {
      setErrors(prev => ({ ...prev, [name]: undefined }));
    }
  };

  return (
    <div className="nova-deep-space nova-login-canvas relative min-h-screen w-full overflow-hidden font-sans antialiased text-slate-100 flex items-center justify-center">
      <div className="nova-grid-overlay absolute inset-0 pointer-events-none" />

      {/* 大胆 SVG 深空装饰 */}
      <svg className="absolute inset-0 w-full h-full pointer-events-none" viewBox="0 0 1600 900" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
        <defs>
          <linearGradient id="nova-orbit-grad" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#3b82f6" stopOpacity="0.55" />
            <stop offset="55%" stopColor="#8b5cf6" stopOpacity="0.38" />
            <stop offset="100%" stopColor="#d946ef" stopOpacity="0.10" />
          </linearGradient>
          <radialGradient id="nova-orb-grad" cx="35%" cy="30%">
            <stop offset="0%" stopColor="#60a5fa" stopOpacity="0.34" />
            <stop offset="100%" stopColor="#7c3aed" stopOpacity="0" />
          </radialGradient>
          <linearGradient id="nova-arc-grad" x1="0%" y1="100%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="#2563eb" stopOpacity="0" />
            <stop offset="50%" stopColor="#a78bfa" stopOpacity="0.45" />
            <stop offset="100%" stopColor="#e879f9" stopOpacity="0" />
          </linearGradient>
        </defs>

        <circle cx="330" cy="420" r="410" fill="url(#nova-orb-grad)" className="nova-animate-glow" />
        <circle cx="1420" cy="740" r="300" fill="url(#nova-orb-grad)" opacity="0.55" />

        <g className="nova-animate-orbit" style={{ transformOrigin: '330px 450px' }}>
          <circle cx="330" cy="450" r="290" fill="none" stroke="url(#nova-orbit-grad)" strokeWidth="1.2" strokeDasharray="4 9" />
          <circle cx="330" cy="450" r="215" fill="none" stroke="url(#nova-orbit-grad)" strokeWidth="1" strokeDasharray="90 22 4 22" />
          <circle cx="620" cy="450" r="5" fill="#a78bfa" />
          <circle cx="115" cy="450" r="3.5" fill="#60a5fa" />
        </g>
        <circle cx="330" cy="450" r="355" fill="none" stroke="url(#nova-arc-grad)" strokeWidth="0.8" />
        <circle cx="330" cy="450" r="150" fill="none" stroke="rgba(129,140,248,0.16)" strokeWidth="1" />

        <path d="M40 760 L210 650 L330 710 L520 580 L690 640" fill="none" stroke="url(#nova-arc-grad)" strokeWidth="1.2" />
        <path d="M1010 110 L1170 190 L1340 140 L1540 250" fill="none" stroke="url(#nova-arc-grad)" strokeWidth="1.2" />
        <path d="M1290 520 L1410 460 L1560 540" fill="none" stroke="url(#nova-arc-grad)" strokeWidth="1" />

        {[[90,140,2],[240,90,1.5],[510,170,2],[650,280,1.5],[980,260,2],[1180,90,2],[1460,180,1.5],[1520,420,2],[1200,640,1.5],[880,780,2],[460,830,1.5],[150,560,2],[720,90,1.5],[1370,760,2]].map(([x,y,r],i) => (
          <circle key={i} cx={x} cy={y} r={r} fill={i % 3 === 0 ? '#a78bfa' : '#93c5fd'} opacity="0.65" />
        ))}

        <path d="M1440 640 L1520 690 L1520 790 L1440 840 L1360 790 L1360 690 Z" fill="none" stroke="rgba(167,139,250,0.22)" strokeWidth="1.2" className="nova-animate-float" />
        <path d="M70 200 L130 236 L130 308 L70 344 L10 308 L10 236 Z" fill="none" stroke="rgba(96,165,250,0.18)" strokeWidth="1" />
      </svg>

      <div className="relative z-10 w-full max-w-6xl mx-auto px-6 lg:px-10 grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">

        {/* 左侧品牌展示区（大屏） */}
        <div className="hidden lg:flex lg:col-span-7 flex-col justify-center pr-6 nova-animate-rise">
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full border border-indigo-400/25 bg-indigo-500/10 text-xs font-medium text-indigo-200 tracking-wide w-fit mb-8">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 shadow-[0_0_10px_#34d399]" />
            NOVA INTELLIGENT SERVICE PLATFORM
          </div>

          <h1 className="text-6xl xl:text-7xl font-bold tracking-tight leading-none mb-5">
            <span className="nova-gradient-text">NOVA</span>
          </h1>
          <p className="text-2xl xl:text-3xl font-medium text-slate-100/90 mb-4">
            全链路 AI 智能客服工作台
          </p>
          <p className="text-sm text-slate-400 leading-7 max-w-lg mb-10">
            融合适配多模型编排、RAG 知识引擎与全渠道实时对话。
            从知识入库到流式应答，一站式构建企业级智能服务中枢。
          </p>

          <div className="grid grid-cols-3 gap-3.5 max-w-xl">
            {[
              { icon: Sparkles, title: 'Agent 编排', desc: '多模型 · 工具调用' },
              { icon: Workflow, title: '知识引擎', desc: 'RAG · 语义检索' },
              { icon: Radio, title: '全渠道接入', desc: '实时流式通道' },
            ].map(({ icon: Icon, title, desc }) => (
              <div key={title} className="nova-glass rounded-xl p-4 hover:border-indigo-400/35 transition-colors">
                <Icon className="w-5 h-5 text-indigo-300 mb-2.5" />
                <div className="text-sm font-medium text-slate-100 mb-0.5">{title}</div>
                <div className="text-[11px] text-slate-400">{desc}</div>
              </div>
            ))}
          </div>

          <div className="mt-10 flex items-center gap-3 text-xs text-slate-500">
            <ShieldCheck className="w-4 h-4 text-emerald-400/80" />
            <span>企业级权限隔离 · 数据加密存储 · 实时可观测</span>
          </div>
        </div>

        {/* 右侧登录卡片 */}
        <div className="lg:col-span-5 flex justify-center lg:justify-end nova-animate-rise">
          <div className="nova-glass relative w-full max-w-md rounded-2xl p-8 sm:p-10 overflow-hidden">
            <div className="absolute top-0 left-0 right-0 h-[2px] bg-gradient-to-r from-transparent via-indigo-400 to-fuchsia-400 opacity-80" />
            <div className="absolute -top-24 -right-24 w-56 h-56 rounded-full bg-indigo-500/15 blur-3xl pointer-events-none" />

            <div className="flex justify-center mb-7 relative">
              <Link to="/" className="flex items-center gap-3 group">
                <div className="relative">
                  <div className="absolute inset-0 rounded-xl bg-indigo-500/40 blur-lg group-hover:bg-indigo-400/60 transition-colors" />
                  <img src="/logo.svg?v=20261229" alt="Nova CS Logo" className="relative w-11 h-11 select-none" />
                </div>
                <span className="font-bold text-3xl tracking-wide nova-gradient-text">{t('brand.name')}</span>
              </Link>
            </div>

            <h2 className="text-xl font-semibold text-center text-slate-100 mb-1.5">{t('auth.login.title')}</h2>
            <p className="text-xs text-center text-slate-400 mb-7">登录以进入智能服务控制台</p>

            {errors.general && (
              <div className="mb-5 p-3 rounded-lg bg-rose-500/10 border border-rose-400/30 text-sm text-rose-300">
                {errors.general}
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-5">
              <div>
                <label htmlFor="email" className="block text-xs font-medium text-slate-300 mb-2 tracking-wide">
                  {t('auth.login.emailOrUsername')}
                </label>
                <input
                  type="text" id="email" name="email" required
                  value={formData.email} onChange={handleInputChange}
                  className={`nova-input w-full px-4 py-3 rounded-lg text-sm ${errors.email ? '!border-rose-400/60' : ''}`}
                  placeholder={t('auth.login.emailOrUsernamePlaceholder')}
                  disabled={isLoading}
                />
                {errors.email && <p className="mt-1.5 text-xs text-rose-300">{errors.email}</p>}
              </div>

              <div>
                <label htmlFor="password" className="block text-xs font-medium text-slate-300 mb-2 tracking-wide">
                  {t('auth.login.password')}
                </label>
                <input
                  type="password" id="password" name="password" required
                  value={formData.password} onChange={handleInputChange}
                  className={`nova-input w-full px-4 py-3 rounded-lg text-sm ${errors.password ? '!border-rose-400/60' : ''}`}
                  placeholder={t('auth.login.passwordPlaceholder')}
                  disabled={isLoading}
                />
                {errors.password && <p className="mt-1.5 text-xs text-rose-300">{errors.password}</p>}

                <div className="flex items-center justify-between mt-3">
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      id="rememberMe" name="rememberMe" type="checkbox"
                      checked={formData.rememberMe} onChange={handleInputChange}
                      className="h-3.5 w-3.5 rounded border-slate-600 bg-slate-800 text-indigo-500 focus:ring-indigo-500/40"
                      disabled={isLoading}
                    />
                    <span className="text-xs text-slate-400">{t('auth.login.rememberMe')}</span>
                  </label>

                  <div className="relative" ref={forgotPasswordRef}>
                    <button
                      type="button"
                      onMouseEnter={() => setShowForgotPassword(true)}
                      onClick={() => setShowForgotPassword(!showForgotPassword)}
                      className="text-xs text-indigo-300 hover:text-indigo-200 transition-colors"
                    >
                      {t('auth.login.forgotPassword', '忘记密码?')}
                    </button>
                    {showForgotPassword && (
                      <div
                        ref={popupRef}
                        className="absolute right-0 top-full mt-2 w-80 p-4 z-50 rounded-xl bg-slate-900/95 border border-indigo-400/25 shadow-2xl backdrop-blur-xl"
                        style={{ minWidth: '320px' }}
                        onClick={(e) => e.stopPropagation()}
                      >
                        <p className="text-xs text-slate-300 mb-3">
                          {t('auth.login.resetAdminInstruction', '执行以下命令可重置 admin 用户')}
                        </p>
                        <div className="bg-slate-950 rounded-lg p-3 flex items-center gap-2 border border-slate-700/60">
                          <code className="text-indigo-200 text-xs font-mono flex-1 whitespace-nowrap min-w-0">
                            docker exec nova-api resetadmin
                          </code>
                          <button
                            type="button" onClick={handleCopyCommand}
                            className="p-1.5 text-slate-400 hover:text-white transition-colors rounded hover:bg-slate-800 flex-shrink-0"
                            title={copied ? t('auth.login.copied', '已复制') : t('auth.login.copy', '复制')}
                          >
                            {copied ? <Check className="w-4 h-4 text-emerald-400" /> : <Copy className="w-4 h-4" />}
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              </div>

              <button
                type="submit" disabled={isLoading}
                className="nova-gradient-button w-full py-3 rounded-lg text-white text-sm font-semibold tracking-wide flex items-center justify-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {isLoading ? (
                  <>
                    <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                    {t('auth.login.loggingIn')}
                  </>
                ) : (
                  <>
                    {t('auth.login.loginButton')}
                    <ArrowRight className="w-4 h-4" />
                  </>
                )}
              </button>
            </form>

            <p className="mt-8 text-center text-[11px] text-slate-500">{t('footer.copyright')}</p>
          </div>
        </div>
      </div>
    </div>
  );
};

export default LoginPage;
