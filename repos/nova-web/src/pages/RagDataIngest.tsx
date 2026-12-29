import React, { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  UploadCloud, FileText, MessageSquarePlus, Search, Database, CheckCircle2,
  AlertCircle, Loader2, Sparkles, Layers, ArrowUpRight, RefreshCw, X, FileUp
} from 'lucide-react';
import KnowledgeBaseApiService, {
  type CollectionResponse,
  type FileResponse,
  type SearchResultDoc,
} from '@/services/knowledgeBaseApi';
import { uploadFileWithProgress, type UploadProgressEvent } from '@/services/fileUploadService';
import { useAuthStore } from '@/stores/authStore';
import { useToast } from '@/hooks/useToast';

type TabKey = 'file' | 'text' | 'qa';

interface UploadRecord {
  id: string;
  name: string;
  progress: number;
  status: 'uploading' | 'processing' | 'completed' | 'error';
  error?: string;
}

/**
 * RAG 数据录入页 — NOVA Deep Space Edition
 * 支持三种真实入库方式：文档上传 / Markdown 文本直录 / QA 问答对
 * 右侧提供实时检索验证与已录入资料清单
 */
const RagDataIngest: React.FC = () => {
  const { t } = useTranslation();
  const { showToast } = useToast();
  const projectId = useAuthStore(state => state.user?.project_id || '');

  const [collections, setCollections] = useState<CollectionResponse[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [loadingCollections, setLoadingCollections] = useState(true);
  const [tab, setTab] = useState<TabKey>('file');

  // 文件上传
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [dragOver, setDragOver] = useState(false);
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [fileTags, setFileTags] = useState('');
  const [fileDesc, setFileDesc] = useState('');
  const [fileLang, setFileLang] = useState('zh');
  const [uploads, setUploads] = useState<UploadRecord[]>([]);

  // 文本直录
  const [textTitle, setTextTitle] = useState('');
  const [textBody, setTextBody] = useState('');
  const [textTags, setTextTags] = useState('');
  const [submittingText, setSubmittingText] = useState(false);

  // QA 问答对
  const [qaQuestion, setQaQuestion] = useState('');
  const [qaAnswer, setQaAnswer] = useState('');
  const [qaCategory, setQaCategory] = useState('');
  const [qaTags, setQaTags] = useState('');
  const [submittingQa, setSubmittingQa] = useState(false);

  // 检索验证 & 已录入清单
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState<SearchResultDoc[]>([]);
  const [searchMs, setSearchMs] = useState<number | null>(null);
  const [searching, setSearching] = useState(false);
  const [files, setFiles] = useState<FileResponse[]>([]);
  const [loadingFiles, setLoadingFiles] = useState(false);

  const selected = collections.find(c => c.id === selectedId);

  const loadCollections = async () => {
    setLoadingCollections(true);
    try {
      const res = await KnowledgeBaseApiService.getCollections({ limit: 100 });
      const list = res.data || [];
      setCollections(list);
      if (list.length && !selectedId) {
        setSelectedId(list[0].id);
      }
    } catch (err) {
      console.error('Failed to load collections:', err);
      showToast('error', '加载知识库失败');
    } finally {
      setLoadingCollections(false);
    }
  };

  const loadFiles = async (collectionId: string) => {
    if (!collectionId) return;
    setLoadingFiles(true);
    try {
      const res = await KnowledgeBaseApiService.getFiles({ collection_id: collectionId, limit: 20 });
      setFiles(res.data || []);
    } catch (err) {
      console.error('Failed to load files:', err);
    } finally {
      setLoadingFiles(false);
    }
  };

  useEffect(() => { loadCollections(); }, []);
  useEffect(() => {
    setSearchResults([]);
    setSearchMs(null);
    if (selectedId) loadFiles(selectedId);
  }, [selectedId]);

  const parseTags = (raw: string) =>
    raw.split(/[,，\s]+/).map(x => x.trim()).filter(Boolean);

  const handleUpload = async () => {
    if (!selectedId) { showToast('warning', '请先选择知识库'); return; }
    if (!selectedFiles.length) { showToast('warning', '请先选择要上传的文件'); return; }

    const records: UploadRecord[] = selectedFiles.map(f => ({
      id: `${Date.now()}-${f.name}`, name: f.name, progress: 0, status: 'uploading',
    }));
    setUploads(records);
    let okCount = 0;

    for (let i = 0; i < selectedFiles.length; i++) {
      const file = selectedFiles[i];
      const rec = records[i];
      try {
        await uploadFileWithProgress(file, {
          collection_id: selectedId,
          description: fileDesc.trim() || undefined,
          language: fileLang,
          tags: parseTags(fileTags),
          onProgress: (e: UploadProgressEvent) => {
            setUploads(prev => prev.map(r =>
              r.id === rec.id ? { ...r, progress: e.progress, status: e.status } : r
            ));
          },
        });
        okCount++;
        setUploads(prev => prev.map(r =>
          r.id === rec.id ? { ...r, progress: 100, status: 'completed' } : r
        ));
      } catch (err) {
        const msg = err instanceof Error ? err.message : '上传失败';
        setUploads(prev => prev.map(r =>
          r.id === rec.id ? { ...r, status: 'error', error: msg } : r
        ));
      }
    }

    if (okCount) {
      showToast('success', `成功上传 ${okCount} 个文件`, '后台将自动切块、向量化并入库');
      setSelectedFiles([]);
      setFileDesc('');
      setFileTags('');
      if (fileInputRef.current) fileInputRef.current.value = '';
      loadFiles(selectedId);
    } else {
      showToast('error', '上传失败，请检查文件格式与网络');
    }
  };

  const handleTextSubmit = async () => {
    if (!selectedId) { showToast('warning', '请先选择知识库'); return; }
    if (!textTitle.trim() || !textBody.trim()) { showToast('warning', '请填写标题与正文'); return; }
    setSubmittingText(true);
    try {
      const safeName = textTitle.replace(/[\\/:*?"<>|]/g, '_').slice(0, 80) || 'note';
      const file = new File([textBody], `${safeName}.md`, { type: 'text/markdown' });
      await uploadFileWithProgress(file, {
        collection_id: selectedId,
        description: '通过数据录入页创建',
        language: 'zh',
        tags: parseTags(textTags),
      });
      showToast('success', '文本已提交入库', '后台将自动切块并向量化');
      setTextTitle('');
      setTextBody('');
      setTextTags('');
      loadFiles(selectedId);
    } catch (err) {
      showToast('error', err instanceof Error ? err.message : '提交失败');
    } finally {
      setSubmittingText(false);
    }
  };

  const handleQaSubmit = async () => {
    if (!selectedId) { showToast('warning', '请先选择知识库'); return; }
    if (!qaQuestion.trim() || !qaAnswer.trim()) { showToast('warning', '请填写问题与答案'); return; }
    setSubmittingQa(true);
    try {
      await KnowledgeBaseApiService.createQAPair(selectedId, {
        question: qaQuestion.trim(),
        answer: qaAnswer.trim(),
        category: qaCategory.trim() || null,
        tags: parseTags(qaTags),
      });
      showToast('success', '问答对已添加');
      setQaQuestion('');
      setQaAnswer('');
      setQaCategory('');
      setQaTags('');
    } catch (err) {
      showToast('error', err instanceof Error ? err.message : '添加失败');
    } finally {
      setSubmittingQa(false);
    }
  };

  const handleSearch = async () => {
    if (!selectedId || !searchQuery.trim()) { showToast('warning', '请输入检索问题'); return; }
    setSearching(true);
    try {
      const res = await KnowledgeBaseApiService.searchDocuments(
        selectedId, { query: searchQuery.trim(), limit: 5 }, projectId
      );
      setSearchResults(res.results || []);
      setSearchMs(res.search_metadata?.search_time_ms ?? null);
    } catch (err) {
      showToast('error', err instanceof Error ? err.message : '检索失败');
    } finally {
      setSearching(false);
    }
  };

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    const dropped = Array.from(e.dataTransfer.files || []);
    if (dropped.length) setSelectedFiles(prev => [...prev, ...dropped]);
  };

  const statusBadge = (status: FileResponse['status']) => {
    const map: Record<string, { label: string; cls: string }> = {
      completed: { label: '已入库', cls: 'text-emerald-300 bg-emerald-500/10 border-emerald-400/25' },
      processing: { label: '处理中', cls: 'text-sky-300 bg-sky-500/10 border-sky-400/25' },
      pending: { label: '排队中', cls: 'text-amber-300 bg-amber-500/10 border-amber-400/25' },
      failed: { label: '失败', cls: 'text-rose-300 bg-rose-500/10 border-rose-400/25' },
      archived: { label: '已归档', cls: 'text-slate-400 bg-slate-500/10 border-slate-400/20' },
    };
    const m = map[status] || map.pending;
    return <span className={`px-2 py-0.5 rounded-full text-[10px] border ${m.cls}`}>{m.label}</span>;
  };

  return (
    <div className="nova-deep-space relative h-full w-full overflow-y-auto text-slate-100 font-sans antialiased">
      <div className="nova-grid-overlay absolute inset-0 pointer-events-none" />

      {/* SVG 装饰 */}
      <svg className="absolute top-0 right-0 w-[520px] h-[360px] pointer-events-none opacity-70" viewBox="0 0 520 360" aria-hidden="true">
        <defs>
          <linearGradient id="ingest-arc" x1="0" y1="1" x2="1" y2="0">
            <stop offset="0%" stopColor="#3b82f6" stopOpacity="0.35" />
            <stop offset="100%" stopColor="#d946ef" stopOpacity="0.10" />
          </linearGradient>
        </defs>
        <circle cx="440" cy="40" r="200" fill="none" stroke="url(#ingest-arc)" strokeWidth="1" strokeDasharray="5 8" />
        <circle cx="440" cy="40" r="140" fill="none" stroke="url(#ingest-arc)" strokeWidth="1" />
        <circle cx="440" cy="40" r="80" fill="none" stroke="rgba(129,140,248,0.18)" strokeWidth="1" />
        <path d="M180 260 L260 200 L340 230 L440 150" fill="none" stroke="url(#ingest-arc)" strokeWidth="1.2" />
      </svg>

      <div className="relative z-10 max-w-7xl mx-auto px-6 lg:px-10 py-8 nova-animate-rise">
        {/* 页头 */}
        <div className="flex flex-wrap items-start justify-between gap-4 mb-8">
          <div>
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full border border-indigo-400/25 bg-indigo-500/10 text-[11px] font-medium text-indigo-200 tracking-wide mb-3">
              <Database className="w-3.5 h-3.5" />
              RAG DATA INGESTION
            </div>
            <h1 className="text-3xl font-bold tracking-tight mb-2">
              <span className="nova-gradient-text">RAG 数据录入</span>
            </h1>
            <p className="text-sm text-slate-400">
              上传业务文档、录入 Markdown 文本或添加问答对，自动切块、向量化并写入知识库
            </p>
          </div>

          {/* 知识库选择 */}
          <div className="nova-glass rounded-xl px-4 py-3 min-w-[280px]">
            <label className="block text-[11px] text-slate-400 mb-1.5 tracking-wide">目标知识库</label>
            <div className="flex items-center gap-2">
              <Layers className="w-4 h-4 text-indigo-300 shrink-0" />
              <select
                value={selectedId}
                onChange={e => setSelectedId(e.target.value)}
                className="bg-transparent text-sm text-slate-100 flex-1 outline-none cursor-pointer"
                disabled={loadingCollections}
              >
                {loadingCollections && <option value="" className="bg-slate-900">加载中...</option>}
                {collections.map(c => (
                  <option key={c.id} value={c.id} className="bg-slate-900">
                    {c.display_name} · {c.collection_type === 'qa' ? '问答库' : c.collection_type === 'website' ? '网页库' : '文档库'}
                  </option>
                ))}
              </select>
              <button onClick={loadCollections} title="刷新知识库" className="text-slate-400 hover:text-indigo-300 transition-colors">
                <RefreshCw className={`w-3.5 h-3.5 ${loadingCollections ? 'animate-spin' : ''}`} />
              </button>
            </div>
            {selected?.description && (
              <p className="text-[11px] text-slate-500 mt-1.5 truncate max-w-[300px]">{selected.description}</p>
            )}
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* 左侧录入区 */}
          <div className="lg:col-span-7 space-y-5">
            {/* 模式切换 */}
            <div className="nova-glass rounded-xl p-1.5 inline-flex gap-1">
              {([
                { key: 'file', label: '文档上传', icon: UploadCloud },
                { key: 'text', label: '文本直录', icon: FileUp },
                { key: 'qa', label: 'QA 问答对', icon: MessageSquarePlus },
              ] as const).map(({ key, label, icon: Icon }) => (
                <button
                  key={key}
                  onClick={() => setTab(key)}
                  className={`flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-medium transition-all ${
                    tab === key
                      ? 'bg-gradient-to-r from-blue-600/40 to-violet-600/40 text-white border border-indigo-400/30 shadow-[0_0_20px_-6px_rgba(99,102,241,0.6)]'
                      : 'text-slate-400 hover:text-slate-200 hover:bg-white/5'
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  {label}
                </button>
              ))}
            </div>

            {/* 文档上传 */}
            {tab === 'file' && (
              <div className="nova-glass rounded-2xl p-6 space-y-5">
                <div
                  onDragOver={e => { e.preventDefault(); setDragOver(true); }}
                  onDragLeave={() => setDragOver(false)}
                  onDrop={onDrop}
                  onClick={() => fileInputRef.current?.click()}
                  className={`rounded-xl border-2 border-dashed p-8 text-center cursor-pointer transition-all ${
                    dragOver
                      ? 'border-indigo-400 bg-indigo-500/10'
                      : 'border-slate-600/40 hover:border-indigo-400/50 hover:bg-indigo-500/5'
                  }`}
                >
                  <input
                    ref={fileInputRef} type="file" multiple className="hidden"
                    accept=".md,.markdown,.txt,.pdf,.docx,.doc,.csv,.json"
                    onChange={e => setSelectedFiles(prev => [...prev, ...Array.from(e.target.files || [])])}
                  />
                  <div className="w-12 h-12 rounded-xl bg-indigo-500/15 border border-indigo-400/25 flex items-center justify-center mx-auto mb-3">
                    <UploadCloud className="w-6 h-6 text-indigo-300" />
                  </div>
                  <p className="text-sm text-slate-200 font-medium mb-1">拖拽文件到此处，或点击选择</p>
                  <p className="text-xs text-slate-500">支持 Markdown / TXT / PDF / DOCX / CSV / JSON，可多选</p>
                </div>

                {selectedFiles.length > 0 && (
                  <div className="space-y-1.5">
                    {selectedFiles.map((f, idx) => (
                      <div key={`${f.name}-${idx}`} className="flex items-center gap-2.5 px-3 py-2 rounded-lg bg-slate-900/60 border border-slate-700/40">
                        <FileText className="w-4 h-4 text-indigo-300 shrink-0" />
                        <span className="text-xs text-slate-200 flex-1 truncate">{f.name}</span>
                        <span className="text-[10px] text-slate-500">{(f.size / 1024).toFixed(1)} KB</span>
                        <button
                          onClick={() => setSelectedFiles(prev => prev.filter((_, i) => i !== idx))}
                          className="text-slate-500 hover:text-rose-300"
                        ><X className="w-3.5 h-3.5" /></button>
                      </div>
                    ))}
                  </div>
                )}

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <div className="sm:col-span-2">
                    <label className="block text-xs text-slate-400 mb-1.5">标签（逗号分隔）</label>
                    <input value={fileTags} onChange={e => setFileTags(e.target.value)}
                      placeholder="配送, 企业服务" className="nova-input w-full px-3 py-2 rounded-lg text-xs" />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-400 mb-1.5">语言</label>
                    <select value={fileLang} onChange={e => setFileLang(e.target.value)}
                      className="nova-input w-full px-3 py-2 rounded-lg text-xs">
                      <option value="zh">中文</option>
                      <option value="en">English</option>
                    </select>
                  </div>
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1.5">描述（可选）</label>
                  <input value={fileDesc} onChange={e => setFileDesc(e.target.value)}
                    placeholder="例如：2026 企业配送服务手册" className="nova-input w-full px-3 py-2 rounded-lg text-xs" />
                </div>

                <button onClick={handleUpload} disabled={!selectedFiles.length || !selectedId}
                  className="nova-gradient-button w-full py-2.5 rounded-lg text-sm font-semibold text-white flex items-center justify-center gap-2 disabled:opacity-40 disabled:cursor-not-allowed">
                  <UploadCloud className="w-4 h-4" />
                  上传并入库
                </button>

                {uploads.length > 0 && (
                  <div className="space-y-2 pt-2 border-t border-slate-700/40">
                    {uploads.map(u => (
                      <div key={u.id} className="text-xs">
                        <div className="flex items-center justify-between mb-1">
                          <span className="text-slate-300 truncate">{u.name}</span>
                          <span className="flex items-center gap-1.5 shrink-0 ml-2">
                            {u.status === 'completed' && <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />}
                            {u.status === 'error' && <AlertCircle className="w-3.5 h-3.5 text-rose-400" />}
                            {(u.status === 'uploading' || u.status === 'processing') && <Loader2 className="w-3.5 h-3.5 text-indigo-300 animate-spin" />}
                            <span className="text-slate-400">{u.status === 'error' ? u.error : `${u.progress}%`}</span>
                          </span>
                        </div>
                        <div className="h-1 rounded-full bg-slate-800 overflow-hidden">
                          <div className={`h-full transition-all ${u.status === 'error' ? 'bg-rose-500' : 'bg-gradient-to-r from-blue-500 to-violet-500'}`}
                            style={{ width: `${u.progress}%` }} />
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* 文本直录 */}
            {tab === 'text' && (
              <div className="nova-glass rounded-2xl p-6 space-y-4">
                <div>
                  <label className="block text-xs text-slate-400 mb-1.5">文档标题</label>
                  <input value={textTitle} onChange={e => setTextTitle(e.target.value)}
                    placeholder="例如：企业配送服务补充说明"
                    className="nova-input w-full px-3 py-2.5 rounded-lg text-sm" />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1.5">正文内容（Markdown / 纯文本）</label>
                  <textarea value={textBody} onChange={e => setTextBody(e.target.value)} rows={10}
                    placeholder={'## 服务条款\n\n在此粘贴业务规则、产品说明、FAQ 等内容...'}
                    className="nova-input w-full px-3 py-2.5 rounded-lg text-sm font-mono leading-6 resize-y" />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1.5">标签（逗号分隔）</label>
                  <input value={textTags} onChange={e => setTextTags(e.target.value)}
                    placeholder="配送, 规则" className="nova-input w-full px-3 py-2 rounded-lg text-xs" />
                </div>
                <button onClick={handleTextSubmit} disabled={submittingText || !selectedId}
                  className="nova-gradient-button w-full py-2.5 rounded-lg text-sm font-semibold text-white flex items-center justify-center gap-2 disabled:opacity-40">
                  {submittingText ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileUp className="w-4 h-4" />}
                  提交文本入库
                </button>
              </div>
            )}

            {/* QA 问答对 */}
            {tab === 'qa' && (
              <div className="nova-glass rounded-2xl p-6 space-y-4">
                <div>
                  <label className="block text-xs text-slate-400 mb-1.5">问题</label>
                  <input value={qaQuestion} onChange={e => setQaQuestion(e.target.value)}
                    placeholder="例如：电子回单多久可以下载？"
                    className="nova-input w-full px-3 py-2.5 rounded-lg text-sm" />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1.5">答案</label>
                  <textarea value={qaAnswer} onChange={e => setQaAnswer(e.target.value)} rows={5}
                    placeholder="填写准确、简洁的标准答案..."
                    className="nova-input w-full px-3 py-2.5 rounded-lg text-sm leading-6 resize-y" />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs text-slate-400 mb-1.5">分类（可选）</label>
                    <input value={qaCategory} onChange={e => setQaCategory(e.target.value)}
                      placeholder="例如：回单" className="nova-input w-full px-3 py-2 rounded-lg text-xs" />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-400 mb-1.5">标签（逗号分隔）</label>
                    <input value={qaTags} onChange={e => setQaTags(e.target.value)}
                      placeholder="配送, 回单" className="nova-input w-full px-3 py-2 rounded-lg text-xs" />
                  </div>
                </div>
                <button onClick={handleQaSubmit} disabled={submittingQa || !selectedId}
                  className="nova-gradient-button w-full py-2.5 rounded-lg text-sm font-semibold text-white flex items-center justify-center gap-2 disabled:opacity-40">
                  {submittingQa ? <Loader2 className="w-4 h-4 animate-spin" /> : <MessageSquarePlus className="w-4 h-4" />}
                  添加问答对
                </button>
                <p className="text-[11px] text-slate-500">提示：建议选择「问答库」类型的知识库存放 QA 问答对</p>
              </div>
            )}
          </div>

          {/* 右侧：检索验证 + 已录入清单 */}
          <div className="lg:col-span-5 space-y-5">
            {/* 检索验证 */}
            <div className="nova-glass rounded-2xl p-6">
              <div className="flex items-center gap-2 mb-4">
                <div className="w-8 h-8 rounded-lg bg-indigo-500/15 border border-indigo-400/25 flex items-center justify-center">
                  <Search className="w-4 h-4 text-indigo-300" />
                </div>
                <div>
                  <h3 className="text-sm font-semibold text-slate-100">实时检索验证</h3>
                  <p className="text-[11px] text-slate-500">验证刚录入的数据是否可被召回</p>
                </div>
              </div>

              <div className="flex gap-2">
                <input value={searchQuery} onChange={e => setSearchQuery(e.target.value)}
                  onKeyDown={e => e.key === 'Enter' && handleSearch()}
                  placeholder="输入问题，如：批量下单最多多少单？"
                  className="nova-input flex-1 px-3 py-2 rounded-lg text-xs" />
                <button onClick={handleSearch} disabled={searching || !selectedId}
                  className="px-3.5 py-2 rounded-lg bg-indigo-500/25 hover:bg-indigo-500/35 border border-indigo-400/30 text-xs font-medium text-indigo-100 transition-colors flex items-center gap-1.5 disabled:opacity-40">
                  {searching ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <ArrowUpRight className="w-3.5 h-3.5" />}
                  检索
                </button>
              </div>

              {searchMs !== null && (
                <p className="text-[10px] text-slate-500 mt-2">
                  命中 {searchResults.length} 条 · 耗时 {searchMs} ms
                </p>
              )}

              <div className="space-y-2.5 mt-4 max-h-[300px] overflow-y-auto pr-1">
                {searchResults.map((r, i) => (
                  <div key={r.id || i} className="rounded-lg bg-slate-900/60 border border-slate-700/40 p-3">
                    <div className="flex items-center justify-between mb-1.5">
                      <span className="text-[10px] text-indigo-300 flex items-center gap-1">
                        <Sparkles className="w-3 h-3" />
                        {r.citation?.source || r.document_title || `片段 ${i + 1}`}
                      </span>
                      <span className="text-[10px] text-emerald-300 font-mono">
                        {(r.score ?? r.relevance_score ?? 0).toFixed(3)}
                      </span>
                    </div>
                    <p className="text-xs text-slate-300 leading-5 line-clamp-4">
                      {r.content_preview || r.content}
                    </p>
                  </div>
                ))}
                {searchMs !== null && !searchResults.length && (
                  <p className="text-xs text-slate-500 text-center py-6">未命中相关内容，请确认文档已完成向量化</p>
                )}
              </div>
            </div>

            {/* 已录入文件 */}
            <div className="nova-glass rounded-2xl p-6">
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-sm font-semibold text-slate-100">已录入资料</h3>
                <button onClick={() => selectedId && loadFiles(selectedId)}
                  className="text-slate-400 hover:text-indigo-300 transition-colors" title="刷新">
                  <RefreshCw className={`w-3.5 h-3.5 ${loadingFiles ? 'animate-spin' : ''}`} />
                </button>
              </div>
              <div className="space-y-2 max-h-[280px] overflow-y-auto pr-1">
                {files.map(f => (
                  <div key={f.id} className="flex items-center gap-2.5 px-3 py-2.5 rounded-lg bg-slate-900/60 border border-slate-700/40">
                    <FileText className="w-4 h-4 text-indigo-300 shrink-0" />
                    <div className="min-w-0 flex-1">
                      <p className="text-xs text-slate-200 truncate">{f.original_filename}</p>
                      <p className="text-[10px] text-slate-500">
                        {f.document_count} 切片 · {f.total_tokens} tokens
                      </p>
                    </div>
                    {statusBadge(f.status)}
                  </div>
                ))}
                {!loadingFiles && !files.length && (
                  <p className="text-xs text-slate-500 text-center py-6">
                    {selected ? '该知识库暂无文档' : '请先选择知识库'}
                  </p>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default RagDataIngest;
