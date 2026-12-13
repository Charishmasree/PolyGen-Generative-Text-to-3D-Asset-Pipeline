import React, { useState, useEffect } from 'react';
import ModelViewer from './components/ModelViewer';
import { 
  Sparkles, 
  Download, 
  Layers, 
  Cpu, 
  Clock, 
  AlertCircle, 
  History, 
  Wand2, 
  Shapes, 
  ChevronRight,
  FolderOpen,
  HardDrive,
  Image as ImageIcon,
  Palette,
  Sliders,
  Scissors,
  SplitSquareHorizontal
} from 'lucide-react';

const API_BASE =
  typeof window !== 'undefined' && window.location.port === '8000'
    ? ''
    : 'http://localhost:8000';

const PRESET_PROMPTS = [
  { label: '🗡️ Rusty Sword with Sapphire', prompt: 'A rusty medieval broadsword with a glowing blue sapphire in the hilt.' },
  { label: '🚀 Sci-Fi Spaceship', prompt: 'futuristic starfighter spaceship with swept wings and twin engines' },
  { label: '🪑 Low-Poly Chair', prompt: 'a minimalist modern wooden armchair' },
  { label: '🏎️ Flying Car', prompt: 'a sleek cyberpunk hovercar with aerofoil spoilers' },
  { label: '🌲 Pine Tree', prompt: 'a stylized low-poly pine tree with tiered foliage' },
  { label: '☕ Coffee Mug', prompt: 'a ceramic coffee mug with round handle' },
  { label: '🛡️ Battle Shield', prompt: 'an ornate medieval heater shield with central boss' },
  { label: '💎 Diamond Gem', prompt: 'a brilliant-cut faceted crystal gemstone' },
  { label: '🏡 Cottage House', prompt: 'a cozy low-poly house with pitched gable roof and chimney' },
];

export default function App() {
  const [prompt, setPrompt] = useState('A rusty medieval broadsword with a glowing blue sapphire in the hilt.');
  const [style, setStyle] = useState('realistic');
  const [provider, setProvider] = useState('auto');
  const [pipelineMode, setPipelineMode] = useState('full_asset'); // 'full_asset' (Week 2) | 'mesh_only' (Week 1)
  const [isGenerating, setIsGenerating] = useState(false);
  const [error, setError] = useState(null);
  const [currentModel, setCurrentModel] = useState(null);
  const [history, setHistory] = useState([]);
  const [backendStatus, setBackendStatus] = useState('checking'); // 'online' | 'offline' | 'checking'
  const [liveStats, setLiveStats] = useState(null);

  // Week 3: QEM Mesh Optimization state
  const [targetPolygons, setTargetPolygons] = useState(10000);
  const [reunwrapAfterOpt, setReunwrapAfterOpt] = useState(true);
  const [isOptimizing, setIsOptimizing] = useState(false);
  const [optimizationResult, setOptimizationResult] = useState(null);
  const [comparisonView, setComparisonView] = useState('optimized'); // 'optimized' | 'original' | 'split'

  // Week 3: PBR Material controls
  const [roughness, setRoughness] = useState(0.55);
  const [metalness, setMetalness] = useState(0.45);
  const [normalScale, setNormalScale] = useState(1.0);
  const [isGeneratingPBR, setIsGeneratingPBR] = useState(false);

  // Check backend health on mount
  useEffect(() => {
    fetchBackendHealth();
    fetchHistory();
  }, []);

  const fetchBackendHealth = async () => {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 3000);
    try {
      const res = await fetch(`${API_BASE}/api/health`, { signal: controller.signal });
      if (res.ok) {
        setBackendStatus('online');
      } else {
        setBackendStatus('offline');
      }
    } catch {
      setBackendStatus('offline');
    } finally {
      clearTimeout(timer);
    }
  };

  const fetchHistory = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/history?limit=12`);
      if (res.ok) {
        const data = await res.json();
        setHistory(data.models || []);
      }
    } catch {
      // Backend may not be running yet
    }
  };

  const handleGenerate = async (e) => {
    if (e) e.preventDefault();
    const cleanPrompt = prompt.trim();
    if (!cleanPrompt) {
      setError('Please enter a descriptive prompt first.');
      return;
    }

    setIsGenerating(true);
    setError(null);
    setOptimizationResult(null);
    setComparisonView('optimized');

    try {
      if (pipelineMode === 'full_asset') {
        // Week 2 + Week 3 PBR: End-to-end Text-to-3D + UV Unwrapping + Texture & PBR Maps
        const res = await fetch(`${API_BASE}/api/generate-full-asset`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            prompt: cleanPrompt,
            style,
            provider
          }),
        });

        const data = await res.json();
        if (!res.ok) {
          throw new Error(data.detail || `Server error (${res.status})`);
        }

        const fullModelUrl = `${API_BASE}${data.final_asset.obj_url}`;
        const fullTextureUrl = `${API_BASE}${data.final_asset.texture_url}`;
        const fullNormalUrl = data.final_asset.normal_url ? `${API_BASE}${data.final_asset.normal_url}` : null;
        const fullRoughnessUrl = data.final_asset.roughness_url ? `${API_BASE}${data.final_asset.roughness_url}` : null;
        const fullMetalnessUrl = data.final_asset.metalness_url ? `${API_BASE}${data.final_asset.metalness_url}` : null;

        const origFaces = data.pipeline_stages.mesh_processing.processed_faces || data.pipeline_stages['3d_generation'].face_count;
        setTargetPolygons(Math.max(20, Math.round(origFaces * 0.5)));

        const modelEntry = {
          model_id: data.model_id,
          prompt: data.prompt,
          style,
          filename: data.final_asset.obj_filename,
          texture_filename: data.final_asset.texture_filename,
          full_model_url: fullModelUrl,
          full_texture_url: fullTextureUrl,
          full_normal_url: fullNormalUrl,
          full_roughness_url: fullRoughnessUrl,
          full_metalness_url: fullMetalnessUrl,
          download_url: `${API_BASE}${data.final_asset.obj_download_url}`,
          texture_download_url: `${API_BASE}${data.final_asset.texture_url}?download=true`,
          pipeline_stages: data.pipeline_stages,
          metadata: {
            vertex_count: data.pipeline_stages.mesh_processing.processed_vertices,
            face_count: origFaces,
            uv_count: data.pipeline_stages.mesh_processing.processed_uvs,
            provider: `${data.pipeline_stages['3d_generation'].provider} + ${data.pipeline_stages.texture_generation.provider}`,
            generation_time_ms: data.total_pipeline_time_ms,
            unwrapping_method: data.pipeline_stages.mesh_processing.unwrapping_method,
            texture_status: data.pipeline_stages.texture_generation.status_message,
          }
        };

        setCurrentModel(modelEntry);
      } else {
        // Week 1: 3D Mesh Only
        const res = await fetch(`${API_BASE}/api/generate`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            prompt: cleanPrompt,
            style,
            provider
          }),
        });

        const data = await res.json();
        if (!res.ok) {
          throw new Error(data.detail || `Server error (${res.status})`);
        }

        const fullModelUrl = data.model_url.startsWith('http')
          ? data.model_url
          : `${API_BASE}${data.model_url}`;

        const origFaces = data.metadata?.face_count || 1000;
        setTargetPolygons(Math.max(20, Math.round(origFaces * 0.5)));

        const modelEntry = {
          ...data,
          full_model_url: fullModelUrl,
          full_texture_url: null,
          full_normal_url: null,
          full_roughness_url: null,
          full_metalness_url: null,
          download_url: `${API_BASE}${data.download_url}`,
        };

        setCurrentModel(modelEntry);
      }

      setLiveStats(null);
      setBackendStatus('online');
      fetchHistory();
    } catch (err) {
      console.error('Generation failed:', err);
      setError(err.message || 'Failed to connect to backend server. Ensure FastAPI is running on port 8000.');
    } finally {
      setIsGenerating(false);
    }
  };

  const handleOptimizeMesh = async (overrideReduction = null) => {
    if (!currentModel?.filename) {
      setError('Generate or select a 3D model before running QEM optimization.');
      return;
    }

    setIsOptimizing(true);
    setError(null);

    try {
      const payload = {
        mesh_filename: currentModel.filename,
        reunwrap_uvs: reunwrapAfterOpt,
        texture_filename: currentModel.texture_filename || null,
      };
      if (overrideReduction !== null) {
        payload.target_reduction = overrideReduction;
      } else {
        payload.target_faces = Math.max(4, Number(targetPolygons) || 10000);
      }

      const res = await fetch(`${API_BASE}/api/optimize-mesh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || `Optimization error (${res.status})`);
      }

      setOptimizationResult({
        ...data,
        full_optimized_url: `${API_BASE}${data.optimized_model_url}`,
        full_download_url: `${API_BASE}${data.download_url}`,
      });
      setComparisonView('optimized');
      fetchHistory();
    } catch (err) {
      console.error('QEM Optimization failed:', err);
      setError(err.message || 'Failed to optimize mesh.');
    } finally {
      setIsOptimizing(false);
    }
  };

  const handleGeneratePBRMaps = async () => {
    if (!currentModel?.texture_filename) return;
    setIsGeneratingPBR(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/generate-pbr-maps`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          texture_filename: currentModel.texture_filename,
          prompt: currentModel.prompt || prompt,
          model_id: currentModel.model_id,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Failed to generate PBR maps');

      setCurrentModel((prev) => ({
        ...prev,
        full_normal_url: data.normal_url ? `${API_BASE}${data.normal_url}` : prev.full_normal_url,
        full_roughness_url: data.roughness_url ? `${API_BASE}${data.roughness_url}` : prev.full_roughness_url,
        full_metalness_url: data.metalness_url ? `${API_BASE}${data.metalness_url}` : prev.full_metalness_url,
      }));
      fetchHistory();
    } catch (err) {
      setError(err.message || 'Failed to derive PBR maps.');
    } finally {
      setIsGeneratingPBR(false);
    }
  };

  const handleSelectHistoryItem = (item) => {
    const fullModelUrl = `${API_BASE}${item.model_url}`;
    const fullTextureUrl = item.texture_url ? `${API_BASE}${item.texture_url}` : null;
    const fullNormalUrl = item.normal_url ? `${API_BASE}${item.normal_url}` : null;
    const fullRoughnessUrl = item.roughness_url ? `${API_BASE}${item.roughness_url}` : null;
    const fullMetalnessUrl = item.metalness_url ? `${API_BASE}${item.metalness_url}` : null;

    setOptimizationResult(null);
    setComparisonView('optimized');
    setCurrentModel({
      model_id: item.model_id,
      prompt: item.filename
        .replace(/^polygen_/, '')
        .replace(/_(processed|optimized)\.obj$/, '')
        .replace(/_[a-f0-9]+\.obj$/, '')
        .replace(/_/g, ' '),
      filename: item.filename,
      texture_filename: item.texture_filename || null,
      full_model_url: fullModelUrl,
      full_texture_url: fullTextureUrl,
      full_normal_url: fullNormalUrl,
      full_roughness_url: fullRoughnessUrl,
      full_metalness_url: fullMetalnessUrl,
      download_url: `${API_BASE}${item.download_url}`,
      texture_download_url: fullTextureUrl ? `${fullTextureUrl}?download=true` : null,
      file_size: item.file_size,
      metadata: {
        provider: item.is_optimized
          ? 'Week 3 (QEM Optimized)'
          : item.is_processed
            ? 'Week 2 (UV Unwrapped)'
            : 'Week 1 Mesh',
        generation_time_ms: 0,
      }
    });
  };

  const handlePresetClick = (preset) => {
    setPrompt(preset.prompt);
    setError(null);
  };

  const handleOpenOutputFolder = async () => {
    try {
      await fetch(`${API_BASE}/api/open-folder`, { method: 'POST' });
    } catch (err) {
      console.error('Failed to open output folder:', err);
    }
  };

  const handleModelLoaded = (stats) => {
    setLiveStats(stats);
    if (!optimizationResult && stats?.faceCount) {
      setTargetPolygons((prev) => (prev === 10000 ? Math.max(20, Math.round(stats.faceCount * 0.5)) : prev));
    }
  };

  const handleModelError = (errMsg) => {
    setError(errMsg);
  };

  // Determine active URLs for single vs Before/After comparison mode
  const activeViewerUrl = optimizationResult
    ? comparisonView === 'original'
      ? currentModel?.full_model_url
      : optimizationResult.full_optimized_url
    : currentModel?.full_model_url;

  const comparisonOriginalUrl =
    optimizationResult && comparisonView === 'split' ? currentModel?.full_model_url : null;

  return (
    <div className="polygen-app">
      {/* Top Navigation Bar */}
      <header className="app-header">
        <div className="brand-section">
          <div className="brand-logo">
            <Shapes size={22} className="logo-icon" />
          </div>
          <div>
            <div className="brand-title-row">
              <h1 className="brand-title">PolyGen</h1>
              <span className="brand-badge">Week 3: QEM & PBR</span>
            </div>
            <p className="brand-subtitle">AI-Powered Text-to-3D Asset Generation & Optimization Pipeline</p>
          </div>
        </div>

        <div className="header-status">
          <button
            type="button"
            className="header-folder-btn"
            onClick={handleOpenOutputFolder}
            title="Open Desktop outputs folder where 3D models, textures, and optimized meshes are saved"
          >
            <FolderOpen size={15} />
            <span>Open Outputs Folder</span>
          </button>
          <div className={`status-pill ${backendStatus}`}>
            <span className="status-dot"></span>
            <span>
              {backendStatus === 'online' && 'FastAPI Connected (Port 8000)'}
              {backendStatus === 'offline' && 'Backend Offline (Run uvicorn)'}
              {backendStatus === 'checking' && 'Checking Connection...'}
            </span>
          </div>
        </div>
      </header>

      {/* Main Studio Layout */}
      <main className="studio-layout">
        {/* Left Control Panel */}
        <aside className="control-sidebar">
          {/* Prompt Section */}
          <section className="panel-card">
            <div className="card-header">
              <Sparkles size={18} className="text-primary" />
              <h2>Text Prompt</h2>
            </div>

            <form onSubmit={handleGenerate} className="prompt-form">
              <div className="textarea-wrapper">
                <textarea
                  className="prompt-textarea"
                  rows={3}
                  placeholder="Describe your 3D asset (e.g. 'A rusty medieval broadsword with a glowing blue sapphire in the hilt')..."
                  value={prompt}
                  onChange={(e) => setPrompt(e.target.value)}
                  maxLength={500}
                  disabled={isGenerating}
                />
                <div className="char-count">{prompt.length} / 500</div>
              </div>

              {/* Quick Preset Prompts */}
              <div className="preset-container">
                <span className="preset-label">Suggested Prompts:</span>
                <div className="preset-chips">
                  {PRESET_PROMPTS.map((p, idx) => (
                    <button
                      key={idx}
                      type="button"
                      className="preset-chip"
                      onClick={() => handlePresetClick(p)}
                      title={p.prompt}
                    >
                      {p.label}
                    </button>
                  ))}
                </div>
              </div>

              {/* Pipeline Mode Selector */}
              <div className="pipeline-mode-selector">
                <span className="setting-label">Pipeline Mode:</span>
                <div className="mode-toggle-group">
                  <button
                    type="button"
                    className={`mode-btn ${pipelineMode === 'full_asset' ? 'active' : ''}`}
                    onClick={() => setPipelineMode('full_asset')}
                  >
                    <Palette size={14} />
                    <span>Full PBR Asset (W2+W3)</span>
                  </button>
                  <button
                    type="button"
                    className={`mode-btn ${pipelineMode === 'mesh_only' ? 'active' : ''}`}
                    onClick={() => setPipelineMode('mesh_only')}
                  >
                    <Shapes size={14} />
                    <span>3D Mesh Only (W1)</span>
                  </button>
                </div>
              </div>

              {/* Generation Settings */}
              <div className="settings-grid">
                <div className="setting-field">
                  <label>Art Style</label>
                  <select 
                    value={style} 
                    onChange={(e) => setStyle(e.target.value)}
                    disabled={isGenerating}
                  >
                    <option value="realistic">Realistic PBR</option>
                    <option value="low-poly">Low-Poly</option>
                    <option value="stylized">Stylized</option>
                  </select>
                </div>

                <div className="setting-field">
                  <label>3D Engine</label>
                  <select 
                    value={provider} 
                    onChange={(e) => setProvider(e.target.value)}
                    disabled={isGenerating}
                  >
                    <option value="auto">Auto (Procedural + AI)</option>
                    <option value="local">Local Procedural AI</option>
                    <option value="meshy">Meshy API (Cloud)</option>
                    <option value="tripo">Tripo3D API (Cloud)</option>
                  </select>
                </div>
              </div>

              {/* Generate Button */}
              <button
                type="submit"
                className={`generate-btn ${isGenerating ? 'loading' : ''}`}
                disabled={isGenerating || !prompt.trim()}
              >
                {isGenerating ? (
                  <>
                    <span className="btn-spinner"></span>
                    <span>
                      {pipelineMode === 'full_asset'
                        ? 'Synthesizing Mesh, UVs & PBR Maps...'
                        : 'Synthesizing 3D Geometry...'}
                    </span>
                  </>
                ) : (
                  <>
                    <Wand2 size={18} />
                    <span>
                      {pipelineMode === 'full_asset'
                        ? 'Generate Textured 3D Asset'
                        : 'Generate 3D Model'}
                    </span>
                  </>
                )}
              </button>
            </form>

            {/* Error Message Display */}
            {error && (
              <div className="error-banner">
                <AlertCircle size={18} />
                <div className="error-content">
                  <strong>Pipeline Notice</strong>
                  <p>{error}</p>
                </div>
              </div>
            )}
          </section>

          {/* Week 3: QEM Mesh Decimation & Optimization Card */}
          {currentModel && (
            <section className="panel-card optimization-card">
              <div className="card-header">
                <Scissors size={18} className="text-primary" />
                <h2>Mesh Optimization (QEM)</h2>
              </div>

              <div className="opt-controls">
                <div className="opt-input-row">
                  <label htmlFor="target-polys">Target Polygons</label>
                  <input
                    id="target-polys"
                    type="number"
                    min={4}
                    max={500000}
                    value={targetPolygons}
                    onChange={(e) => setTargetPolygons(e.target.value)}
                    disabled={isOptimizing}
                    className="opt-number-input"
                  />
                </div>

                <div className="preset-chips">
                  <button
                    type="button"
                    className="preset-chip"
                    onClick={() => handleOptimizeMesh(0.5)}
                    disabled={isOptimizing}
                    title="Reduce polygon count by 50%"
                  >
                    -50% Quick
                  </button>
                  <button
                    type="button"
                    className="preset-chip"
                    onClick={() => setTargetPolygons(100)}
                    disabled={isOptimizing}
                  >
                    100
                  </button>
                  <button
                    type="button"
                    className="preset-chip"
                    onClick={() => setTargetPolygons(1000)}
                    disabled={isOptimizing}
                  >
                    1,000
                  </button>
                  <button
                    type="button"
                    className="preset-chip"
                    onClick={() => setTargetPolygons(10000)}
                    disabled={isOptimizing}
                  >
                    10,000
                  </button>
                </div>

                <label className="checkbox-row">
                  <input
                    type="checkbox"
                    checked={reunwrapAfterOpt}
                    onChange={(e) => setReunwrapAfterOpt(e.target.checked)}
                    disabled={isOptimizing}
                  />
                  <span>Re-unwrap UV coordinates after decimation</span>
                </label>

                <button
                  type="button"
                  className="optimize-btn"
                  onClick={() => handleOptimizeMesh(null)}
                  disabled={isOptimizing}
                >
                  {isOptimizing ? (
                    <>
                      <span className="btn-spinner"></span>
                      <span>Running QEM Simplification...</span>
                    </>
                  ) : (
                    <>
                      <Scissors size={16} />
                      <span>Optimize Mesh (QEM)</span>
                    </>
                  )}
                </button>
              </div>

              {/* Optimization Metrics & Before/After Controls */}
              {optimizationResult && (
                <div className="opt-results-box">
                  <div className="opt-stats-grid">
                    <div className="info-stat">
                      <span className="stat-label">Original Polygons</span>
                      <span className="stat-val">{optimizationResult.stats.original_polygons.toLocaleString()}</span>
                    </div>
                    <div className="info-stat">
                      <span className="stat-label">Optimized Polygons</span>
                      <span className="stat-val highlight-cyan">{optimizationResult.stats.optimized_polygons.toLocaleString()}</span>
                    </div>
                    <div className="info-stat">
                      <span className="stat-label">Polygon Reduction</span>
                      <span className="stat-val highlight-green">
                        -{optimizationResult.stats.reduction_percentage}%
                      </span>
                    </div>
                    <div className="info-stat">
                      <span className="stat-label">QEM Time</span>
                      <span className="stat-val">{optimizationResult.optimization_time_ms} ms</span>
                    </div>
                  </div>

                  {/* Before-and-After Comparison Switcher */}
                  <div className="compare-toggle-row">
                    <span className="setting-label">
                      <SplitSquareHorizontal size={13} /> Before / After View:
                    </span>
                    <div className="compare-btn-group">
                      <button
                        type="button"
                        className={`compare-btn ${comparisonView === 'original' ? 'active' : ''}`}
                        onClick={() => setComparisonView('original')}
                      >
                        Original
                      </button>
                      <button
                        type="button"
                        className={`compare-btn ${comparisonView === 'optimized' ? 'active' : ''}`}
                        onClick={() => setComparisonView('optimized')}
                      >
                        Optimized
                      </button>
                      <button
                        type="button"
                        className={`compare-btn ${comparisonView === 'split' ? 'active' : ''}`}
                        onClick={() => setComparisonView('split')}
                      >
                        Side-by-Side
                      </button>
                    </div>
                  </div>

                  <a
                    href={optimizationResult.full_download_url}
                    download={optimizationResult.optimized_filename}
                    className="download-btn"
                    target="_blank"
                    rel="noreferrer"
                  >
                    <Download size={15} />
                    <span>Download Optimized OBJ</span>
                  </a>
                </div>
              )}
            </section>
          )}

          {/* Week 3: PBR Material System Controls */}
          {currentModel && (
            <section className="panel-card pbr-card">
              <div className="card-header">
                <Sliders size={18} className="text-secondary" />
                <h2>PBR Material System</h2>
              </div>

              <div className="pbr-sliders">
                <div className="slider-row">
                  <div className="slider-label-row">
                    <span>Roughness</span>
                    <code>{roughness.toFixed(2)}</code>
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="1"
                    step="0.01"
                    value={roughness}
                    onChange={(e) => setRoughness(parseFloat(e.target.value))}
                    className="pbr-range"
                  />
                </div>

                <div className="slider-row">
                  <div className="slider-label-row">
                    <span>Metalness</span>
                    <code>{metalness.toFixed(2)}</code>
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="1"
                    step="0.01"
                    value={metalness}
                    onChange={(e) => setMetalness(parseFloat(e.target.value))}
                    className="pbr-range"
                  />
                </div>

                <div className="slider-row">
                  <div className="slider-label-row">
                    <span>Normal Bump Strength</span>
                    <code>{normalScale.toFixed(1)}x</code>
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="2"
                    step="0.1"
                    value={normalScale}
                    onChange={(e) => setNormalScale(parseFloat(e.target.value))}
                    className="pbr-range"
                  />
                </div>
              </div>

              {/* Real Texture Map Status Grid */}
              <div className="pbr-maps-status">
                <div className="pbr-maps-header">
                  <span className="preview-label">Texture Maps Available:</span>
                  {currentModel.full_texture_url && (!currentModel.full_normal_url || !currentModel.full_roughness_url || !currentModel.full_metalness_url) && (
                    <button
                      type="button"
                      className="mini-action-btn"
                      onClick={handleGeneratePBRMaps}
                      disabled={isGeneratingPBR}
                    >
                      {isGeneratingPBR ? 'Generating...' : 'Derive PBR Maps'}
                    </button>
                  )}
                </div>

                <div className="pbr-map-badges">
                  <div className={`pbr-map-chip ${currentModel.full_texture_url ? 'present' : 'missing'}`}>
                    <span>Albedo</span>
                    <strong>{currentModel.full_texture_url ? 'PNG Ready' : 'None'}</strong>
                  </div>
                  <div className={`pbr-map-chip ${currentModel.full_normal_url ? 'present' : 'missing'}`}>
                    <span>Normal</span>
                    <strong>{currentModel.full_normal_url ? 'PNG Ready' : 'None'}</strong>
                  </div>
                  <div className={`pbr-map-chip ${currentModel.full_roughness_url ? 'present' : 'missing'}`}>
                    <span>Roughness</span>
                    <strong>{currentModel.full_roughness_url ? 'PNG Ready' : 'None'}</strong>
                  </div>
                  <div className={`pbr-map-chip ${currentModel.full_metalness_url ? 'present' : 'missing'}`}>
                    <span>Metalness</span>
                    <strong>{currentModel.full_metalness_url ? 'PNG Ready' : 'None'}</strong>
                  </div>
                </div>
              </div>
            </section>
          )}

          {/* Active Model Metadata Card */}
          {currentModel && (
            <section className="panel-card model-info-card">
              <div className="card-header">
                <Layers size={18} className="text-secondary" />
                <h2>Asset Details & Manifest</h2>
              </div>

              {/* Texture Map Preview if available */}
              {currentModel.full_texture_url && (
                <div className="texture-preview-box">
                  <div className="texture-preview-header">
                    <span className="preview-label">Generated Albedo Map:</span>
                    <a
                      href={currentModel.texture_download_url}
                      download={currentModel.texture_filename}
                      className="texture-download-link"
                      target="_blank"
                      rel="noreferrer"
                    >
                      <Download size={13} />
                      <span>PNG</span>
                    </a>
                  </div>
                  <div className="texture-img-wrap">
                    <img 
                      src={currentModel.full_texture_url} 
                      alt="Generated Texture" 
                      className="texture-thumb"
                    />
                  </div>
                  {currentModel.metadata?.texture_status && (
                    <p className="texture-note">{currentModel.metadata.texture_status}</p>
                  )}
                </div>
              )}

              <div className="info-grid">
                <div className="info-stat">
                  <span className="stat-label">Polygons (Faces)</span>
                  <span className="stat-val">
                    {liveStats?.faceCount ?? currentModel.metadata?.face_count ?? '—'}
                  </span>
                </div>
                <div className="info-stat">
                  <span className="stat-label">Vertices</span>
                  <span className="stat-val">
                    {liveStats?.vertexCount ?? currentModel.metadata?.vertex_count ?? '—'}
                  </span>
                </div>
                <div className="info-stat">
                  <span className="stat-label">UV Coordinates</span>
                  <span className="stat-val">
                    {currentModel.metadata?.uv_count ?? (currentModel.full_texture_url ? 'Atlas Unwrapped' : '—')}
                  </span>
                </div>
                <div className="info-stat">
                  <span className="stat-label">Format</span>
                  <span className="stat-val">Wavefront OBJ + MTL</span>
                </div>
              </div>

              <div className="model-meta-footer">
                <div className="meta-badge">
                  <Cpu size={14} />
                  <span>{currentModel.metadata?.provider || 'PolyGen Engine'}</span>
                </div>
                {currentModel.metadata?.generation_time_ms ? (
                  <div className="meta-badge">
                    <Clock size={14} />
                    <span>{currentModel.metadata.generation_time_ms} ms</span>
                  </div>
                ) : null}
              </div>

              {/* Output File Location & Folder Button */}
              <div className="output-folder-box">
                <div className="output-location-text">
                  <HardDrive size={14} className="text-primary" />
                  <span>Saved on Desktop in: <code>outputs/</code></span>
                </div>
                <button
                  type="button"
                  className="folder-action-btn"
                  onClick={handleOpenOutputFolder}
                  title="Open the folder containing this 3D model in File Explorer"
                >
                  <FolderOpen size={14} />
                  <span>Open Outputs Folder</span>
                </button>
              </div>

              {/* Direct OBJ Download Button */}
              <div className="download-buttons-group">
                <a
                  href={currentModel.download_url}
                  download={currentModel.filename}
                  className="download-btn"
                  target="_blank"
                  rel="noreferrer"
                >
                  <Download size={16} />
                  <span>Download OBJ Mesh</span>
                </a>
                {currentModel.full_texture_url && (
                  <a
                    href={currentModel.texture_download_url}
                    download={currentModel.texture_filename}
                    className="download-btn secondary"
                    target="_blank"
                    rel="noreferrer"
                  >
                    <ImageIcon size={16} />
                    <span>Download Texture PNG</span>
                  </a>
                )}
              </div>
            </section>
          )}

          {/* Session History */}
          {history.length > 0 && (
            <section className="panel-card history-card">
              <div className="card-header">
                <History size={18} />
                <h2>Recent Assets</h2>
              </div>
              <div className="history-list">
                {history.map((item, idx) => (
                  <button
                    key={idx}
                    type="button"
                    className={`history-item ${currentModel?.filename === item.filename ? 'active' : ''}`}
                    onClick={() => handleSelectHistoryItem(item)}
                  >
                    <span className="history-name">{item.filename}</span>
                    <ChevronRight size={14} className="history-arrow" />
                  </button>
                ))}
              </div>
            </section>
          )}
        </aside>

        {/* Right 3D Viewport Area */}
        <section className="viewer-viewport-pane">
          <div className="viewport-header">
            <div className="viewport-title-group">
              <h2 className="viewport-title">
                {currentModel ? currentModel.prompt : 'Interactive 3D Viewport'}
              </h2>
              {currentModel && (
                <span className="viewport-filename">
                  {optimizationResult && comparisonView !== 'original'
                    ? optimizationResult.optimized_filename
                    : currentModel.filename}
                </span>
              )}
            </div>

            {currentModel && (
              <div className="header-actions-row">
                <a
                  href={
                    optimizationResult && comparisonView !== 'original'
                      ? optimizationResult.full_download_url
                      : currentModel.download_url
                  }
                  download={
                    optimizationResult && comparisonView !== 'original'
                      ? optimizationResult.optimized_filename
                      : currentModel.filename
                  }
                  className="header-download-btn"
                  title="Download Wavefront OBJ"
                >
                  <Download size={14} />
                  <span>Export OBJ</span>
                </a>
              </div>
            )}
          </div>

          <div className="viewport-canvas-wrapper">
            <ModelViewer
              modelUrl={activeViewerUrl}
              comparisonModelUrl={comparisonOriginalUrl}
              compareSplitView={comparisonView === 'split'}
              textureUrl={currentModel?.full_texture_url}
              normalMapUrl={currentModel?.full_normal_url}
              roughnessMapUrl={currentModel?.full_roughness_url}
              metalnessMapUrl={currentModel?.full_metalness_url}
              roughness={roughness}
              metalness={metalness}
              normalScale={normalScale}
              isLoading={isGenerating || isOptimizing}
              onLoaded={handleModelLoaded}
              onError={handleModelError}
            />
          </div>
        </section>
      </main>
    </div>
  );
}









function OptimizationSummary({ result }) {
  if (!result) return null;

  const original = Number(result.original_faces || 0);
  const optimized = Number(result.optimized_faces || 0);

  const reduction = original > 0
    ? ((original - optimized) / original) * 100
    : 0;

  return (
    <div className="optimization-summary">
      <h3>Week 3 - Optimization Results</h3>

      <p>Original Faces: {original}</p>
      <p>Optimized Faces: {optimized}</p>

      <p>
        Polygon Reduction: {reduction.toFixed(2)}%
      </p>

      <p>
        Status: {optimized < original
          ? "Optimization Successful"
          : "No Polygon Reduction"}
      </p>
    </div>
  );
}

