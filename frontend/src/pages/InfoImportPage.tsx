import { AlertTriangle, CheckCircle2, ImageUp, Save, Settings, UploadCloud, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type ChangeEvent, type FormEvent, type PointerEvent } from "react";
import { PageHeader } from "../components/PageHeader";
import {
  applyBrokerScreenshotImport,
  getImportAiConfig,
  listPortfolioStocks,
  listStocks,
  recognizeBrokerScreenshot,
  updateImportAiConfig,
  type BrokerScreenshotApplyResponse,
  type HoldingImportRow,
  type ImportAiConfig,
  type PortfolioStock,
  type Stock,
  type TradeImportRow
} from "../services/api";

type ImportType = "holding" | "trade";
type CropBounds = {
  left: number;
  top: number;
  right: number;
  bottom: number;
};
type ImportState = {
  file: File | null;
  previewUrl: string | null;
  cropBounds: CropBounds;
  selectedRows: Set<string>;
  isRecognizing: boolean;
  isApplying: boolean;
  error: string | null;
  recognizeDurationMs: number | null;
  brokerHint: string | null;
  warnings: string[];
  applyResult: BrokerScreenshotApplyResponse | null;
};

const emptyImportState: ImportState = {
  file: null,
  previewUrl: null,
  cropBounds: { left: 0, top: 0, right: 1, bottom: 1 },
  selectedRows: new Set(),
  isRecognizing: false,
  isApplying: false,
  error: null,
  recognizeDurationMs: null,
  brokerHint: null,
  warnings: [],
  applyResult: null
};

function formatPercent(value: number) {
  return `${Math.round(value * 100)}%`;
}

function toNumber(value: string) {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function formatDuration(ms: number) {
  if (ms < 1000) {
    return `${ms} ms`;
  }
  return `${(ms / 1000).toFixed(1)} 秒`;
}

function revokePreviewUrls(state: ImportState) {
  if (state.previewUrl) {
    URL.revokeObjectURL(state.previewUrl);
  }
}

function loadImage(src: string) {
  return new Promise<HTMLImageElement>((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error("图片加载失败"));
    image.src = src;
  });
}

function isFullImageBounds(bounds: CropBounds) {
  return bounds.left === 0 && bounds.top === 0 && bounds.right === 1 && bounds.bottom === 1;
}

async function cropImageFile(file: File, previewUrl: string, bounds: CropBounds) {
  const image = await loadImage(previewUrl);
  const canvas = document.createElement("canvas");
  const sourceX = Math.round(bounds.left * image.naturalWidth);
  const sourceY = Math.round(bounds.top * image.naturalHeight);
  const sourceWidth = Math.max(1, Math.round((bounds.right - bounds.left) * image.naturalWidth));
  const sourceHeight = Math.max(1, Math.round((bounds.bottom - bounds.top) * image.naturalHeight));
  canvas.width = sourceWidth;
  canvas.height = sourceHeight;
  const context = canvas.getContext("2d");
  if (!context) {
    throw new Error("无法创建图片画布");
  }
  context.drawImage(image, sourceX, sourceY, sourceWidth, sourceHeight, 0, 0, sourceWidth, sourceHeight);
  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, file.type || "image/png"));
  if (!blob) {
    throw new Error("图片截取失败");
  }
  const extension = file.name.includes(".") ? file.name.slice(file.name.lastIndexOf(".")) : ".png";
  return new File([blob], `${file.name.replace(/\.[^.]+$/, "")}-crop${extension}`, { type: blob.type || file.type });
}

function getStockLabel(stock?: { name?: string | null; ts_code?: string | null; symbol?: string | null } | null) {
  if (!stock) {
    return "未匹配";
  }
  return [stock.name, stock.ts_code || stock.symbol].filter(Boolean).join(" · ") || "未匹配";
}

function canSelectRow(row: { importable: boolean; skip_reason?: string | null }) {
  if (row.importable) {
    return true;
  }
  const reason = row.skip_reason ?? "";
  return !reason.includes("未匹配")
    && !reason.includes("未变化")
    && !reason.includes("已存在")
    && !reason.includes("交易日期");
}

export function InfoImportPage() {
  const [stocks, setStocks] = useState<Stock[]>([]);
  const [portfolioStocks, setPortfolioStocks] = useState<PortfolioStock[]>([]);
  const [activeTab, setActiveTab] = useState<ImportType>("holding");
  const [selectedStockId, setSelectedStockId] = useState<number | null>(null);
  const [broker, setBroker] = useState("");
  const [customBroker, setCustomBroker] = useState("");
  const [holdings, setHoldings] = useState<HoldingImportRow[]>([]);
  const [trades, setTrades] = useState<TradeImportRow[]>([]);
  const [holdingState, setHoldingState] = useState<ImportState>(() => ({ ...emptyImportState, selectedRows: new Set() }));
  const [tradeState, setTradeState] = useState<ImportState>(() => ({ ...emptyImportState, selectedRows: new Set() }));
  const [isAiSettingsOpen, setIsAiSettingsOpen] = useState(false);
  const holdingStateRef = useRef(holdingState);
  const tradeStateRef = useRef(tradeState);

  useEffect(() => {
    void listStocks().then(setStocks).catch(() => setStocks([]));
    void listPortfolioStocks(false).then(setPortfolioStocks).catch(() => setPortfolioStocks([]));
  }, []);

  useEffect(() => {
    holdingStateRef.current = holdingState;
  }, [holdingState]);

  useEffect(() => {
    tradeStateRef.current = tradeState;
  }, [tradeState]);

  useEffect(() => () => {
    revokePreviewUrls(holdingStateRef.current);
    revokePreviewUrls(tradeStateRef.current);
  }, []);

  const activeRows = activeTab === "holding" ? holdings : trades;
  const activeState = activeTab === "holding" ? holdingState : tradeState;
  const setActiveState = activeTab === "holding" ? setHoldingState : setTradeState;
  const selectedCount = useMemo(
    () => activeRows.filter((row) => activeState.selectedRows.has(row.row_id)).length,
    [activeRows, activeState.selectedRows]
  );
  const brokerOptions = useMemo(() => {
    const fromHoldings = portfolioStocks
      .map((stock) => stock.broker?.trim())
      .filter((value): value is string => Boolean(value));
    return Array.from(new Set([...fromHoldings, "广发证券", "招商证券"]));
  }, [portfolioStocks]);
  const selectedBroker = broker === "__custom__" ? customBroker.trim() : broker.trim();

  function updateImportState(importType: ImportType, patch: Partial<ImportState>) {
    const setter = importType === "holding" ? setHoldingState : setTradeState;
    setter((current) => ({ ...current, ...patch }));
  }

  function resetResult(importType: ImportType) {
    if (importType === "holding") {
      setHoldings([]);
    } else {
      setTrades([]);
    }
    updateImportState(importType, {
      selectedRows: new Set(),
      brokerHint: null,
      warnings: [],
      applyResult: null,
      error: null,
      recognizeDurationMs: null
    });
  }

  function handleFileChange(importType: ImportType, event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0] ?? null;
    const current = importType === "holding" ? holdingState : tradeState;
    revokePreviewUrls(current);
    const previewUrl = file ? URL.createObjectURL(file) : null;
    updateImportState(importType, {
      file,
      previewUrl,
      cropBounds: { left: 0, top: 0, right: 1, bottom: 1 }
    });
    resetResult(importType);
  }

  async function handleRecognize(importType: ImportType) {
    const state = importType === "holding" ? holdingState : tradeState;
    if (!state.file) {
      updateImportState(importType, { error: "请先选择截图" });
      return;
    }
    if (importType === "trade" && !selectedStockId) {
      updateImportState(importType, { error: "交易截图请先选择对应股票" });
      return;
    }
    if (importType === "holding" && !selectedBroker) {
      updateImportState(importType, { error: "持仓截图请先填写所在券商" });
      return;
    }
    const startedAt = performance.now();
    resetResult(importType);
    updateImportState(importType, { isRecognizing: true, error: null, applyResult: null, recognizeDurationMs: null });
    try {
      const recognitionFile = state.previewUrl && !isFullImageBounds(state.cropBounds)
        ? await cropImageFile(state.file, state.previewUrl, state.cropBounds)
        : state.file;
      const result = await recognizeBrokerScreenshot(
        importType,
        recognitionFile,
        selectedStockId,
        importType === "holding" ? selectedBroker || null : null
      );
      updateImportState(importType, {
        brokerHint: result.broker_hint ?? null,
        warnings: result.warnings,
        selectedRows: new Set((importType === "holding" ? result.holdings : result.trades)
          .filter((row) => row.importable)
          .map((row) => row.row_id))
      });
      if (importType === "holding") {
        setHoldings(result.holdings.map((row) => ({ ...row, broker: row.broker || selectedBroker || null })));
      } else {
        setTrades(result.trades);
      }
    } catch (err) {
      updateImportState(importType, { error: err instanceof Error ? err.message : "截图识别失败" });
    } finally {
      updateImportState(importType, {
        isRecognizing: false,
        recognizeDurationMs: Math.round(performance.now() - startedAt)
      });
    }
  }

  async function handleApply(importType: ImportType) {
    const state = importType === "holding" ? holdingState : tradeState;
    updateImportState(importType, { isApplying: true, error: null });
    try {
      const result = await applyBrokerScreenshotImport({
        import_type: importType,
        holdings: importType === "holding" ? holdings.filter((row) => state.selectedRows.has(row.row_id)) : [],
        trades: importType === "trade" ? trades.filter((row) => state.selectedRows.has(row.row_id)) : []
      });
      if (importType === "holding") {
        setHoldings(result.holdings);
      } else {
        setTrades(result.trades);
      }
      updateImportState(importType, {
        applyResult: result,
        warnings: result.warnings,
        selectedRows: new Set()
      });
    } catch (err) {
      updateImportState(importType, { error: err instanceof Error ? err.message : "确认导入失败" });
    } finally {
      updateImportState(importType, { isApplying: false });
    }
  }

  function toggleRow(rowId: string) {
    setActiveState((current) => {
      const selectedRows = new Set(current.selectedRows);
      if (selectedRows.has(rowId)) {
        selectedRows.delete(rowId);
      } else {
        selectedRows.add(rowId);
      }
      return { ...current, selectedRows };
    });
  }

  function updateHolding(rowId: string, patch: Partial<HoldingImportRow>) {
    setHoldings((current) => current.map((row) => (row.row_id === rowId ? { ...row, ...patch } : row)));
  }

  function updateTrade(rowId: string, patch: Partial<TradeImportRow>) {
    setTrades((current) => current.map((row) => (row.row_id === rowId ? { ...row, ...patch } : row)));
  }

  function handleTabChange(tab: ImportType) {
    setActiveTab(tab);
    if (tab !== "holding" && broker === "__custom__") {
      setBroker("");
      setCustomBroker("");
      resetResult("holding");
    }
  }

  return (
    <>
      <PageHeader
        title="信息导入"
        eyebrow="从券商截图识别持仓与交易记录，确认后写入系统"
        rightSlot={(
          <button
            aria-label="导入模型设置"
            className="icon-button"
            onClick={() => setIsAiSettingsOpen(true)}
            title="导入模型设置"
            type="button"
          >
            <Settings size={18} />
          </button>
        )}
      />
      <div className="import-tabs" role="tablist" aria-label="信息导入类型">
        <button
          className={activeTab === "holding" ? "active" : ""}
          onClick={() => handleTabChange("holding")}
          role="tab"
          type="button"
        >
          持仓截图
        </button>
        <button
          className={activeTab === "trade" ? "active" : ""}
          onClick={() => handleTabChange("trade")}
          role="tab"
          type="button"
        >
          交易截图
        </button>
      </div>

      <section className="panel import-workbench">
        {activeTab === "holding" ? (
          <HoldingImportControls
            broker={broker}
            brokerOptions={brokerOptions}
            customBroker={customBroker}
            state={holdingState}
            onBrokerChange={(value) => {
              setBroker(value);
              resetResult("holding");
            }}
            onCustomBrokerChange={(value) => {
              setCustomBroker(value);
              resetResult("holding");
            }}
            onFileChange={(event) => handleFileChange("holding", event)}
            onRecognize={() => void handleRecognize("holding")}
          />
        ) : (
          <TradeImportControls
            selectedStockId={selectedStockId}
            state={tradeState}
            stocks={stocks}
            onFileChange={(event) => handleFileChange("trade", event)}
            onRecognize={() => void handleRecognize("trade")}
            onStockChange={(stockId) => {
              setSelectedStockId(stockId);
              resetResult("trade");
            }}
          />
        )}
        <ImportRecognizeMessage error={activeState.error} durationMs={activeState.recognizeDurationMs} />
        <ImportPreview
          applyResult={activeState.applyResult}
          brokerLabel={activeTab === "holding" ? activeState.brokerHint || selectedBroker : activeState.brokerHint}
          cropBounds={activeState.cropBounds}
          previewUrl={activeState.previewUrl}
          rowCount={activeRows.length}
          selectedCount={selectedCount}
          onCropBoundsChange={(cropBounds) => {
            updateImportState(activeTab, { cropBounds, error: null });
            resetResult(activeTab);
          }}
        />
        {[...activeState.warnings, ...activeRows.flatMap((row) => row.warnings)].length ? (
          <div className="import-warning-list">
            {[...activeState.warnings, ...activeRows.flatMap((row) => row.warnings)].slice(0, 8).map((warning, index) => (
              <span key={`${warning}-${index}`}><AlertTriangle size={14} />{warning}</span>
            ))}
          </div>
        ) : null}
      </section>

      <section className="panel">
        <div className="panel-title">
          <h2>{activeTab === "holding" ? "确认持仓数据" : "确认交易记录"}</h2>
          <button
            className="primary-button"
            disabled={activeState.isApplying || selectedCount === 0}
            onClick={() => void handleApply(activeTab)}
            type="button"
          >
            <CheckCircle2 size={16} />
            {activeState.isApplying ? "导入中" : "确认导入"}
          </button>
        </div>
        {activeTab === "holding" ? renderHoldingTable(holdings, holdingState.selectedRows, toggleRow, updateHolding, selectedBroker) : null}
        {activeTab === "trade" ? renderTradeTable(trades, tradeState.selectedRows, toggleRow, updateTrade) : null}
      </section>
      {isAiSettingsOpen ? <ImportAiSettingsDialog onClose={() => setIsAiSettingsOpen(false)} /> : null}
    </>
  );
}

function ImportAiSettingsDialog({ onClose }: { onClose: () => void }) {
  const [config, setConfig] = useState<ImportAiConfig | null>(null);
  const [baseUrl, setBaseUrl] = useState("");
  const [model, setModel] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [clearApiKey, setClearApiKey] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let ignore = false;
    setIsLoading(true);
    void getImportAiConfig()
      .then((nextConfig) => {
        if (ignore) {
          return;
        }
        setConfig(nextConfig);
        setBaseUrl(nextConfig.base_url ?? "");
        setModel(nextConfig.model ?? "");
      })
      .catch((err) => {
        if (!ignore) {
          setError(err instanceof Error ? err.message : "读取模型设置失败");
        }
      })
      .finally(() => {
        if (!ignore) {
          setIsLoading(false);
        }
      });
    return () => {
      ignore = true;
    };
  }, []);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSaving(true);
    setError(null);
    try {
      const nextConfig = await updateImportAiConfig({
        base_url: baseUrl,
        model,
        api_key: clearApiKey ? null : apiKey.trim() || undefined,
        clear_api_key: clearApiKey
      });
      setConfig(nextConfig);
      setBaseUrl(nextConfig.base_url ?? "");
      setModel(nextConfig.model ?? "");
      setApiKey("");
      setClearApiKey(false);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "保存模型设置失败");
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <div className="dialog-backdrop" role="presentation">
      <section className="stock-profile-dialog import-ai-settings-dialog" role="dialog" aria-modal="true" aria-label="导入模型设置">
        <header className="dialog-header">
          <div>
            <h2>导入模型设置</h2>
            <span>{config?.api_key_configured ? `API Key 已配置：${config.api_key_masked ?? "******"}` : "API Key 未配置"}</span>
          </div>
          <div className="dialog-header-actions">
            <button aria-label="关闭" className="icon-button" onClick={onClose} title="关闭" type="button">
              <X size={18} />
            </button>
          </div>
        </header>
        <form className="import-ai-settings-form" onSubmit={(event) => void handleSubmit(event)}>
          {error ? <p className="error-text dialog-error">{error}</p> : null}
          <label>
            API URL
            <input
              disabled={isLoading || isSaving}
              placeholder="https://api.openai.com/v1"
              value={baseUrl}
              onChange={(event) => setBaseUrl(event.target.value)}
            />
          </label>
          <label>
            Model
            <input
              disabled={isLoading || isSaving}
              placeholder="gpt-4.1-mini"
              value={model}
              onChange={(event) => setModel(event.target.value)}
            />
          </label>
          <label>
            API Key
            <input
              disabled={isLoading || isSaving || clearApiKey}
              placeholder={config?.api_key_configured ? "留空则保留当前 Key" : "输入 API Key"}
              type="password"
              value={apiKey}
              onChange={(event) => setApiKey(event.target.value)}
            />
          </label>
          <label className="inline-checkbox import-ai-clear-key">
            <input
              checked={clearApiKey}
              disabled={isLoading || isSaving || !config?.api_key_saved}
              onChange={(event) => setClearApiKey(event.target.checked)}
              type="checkbox"
            />
            清空已保存的 API Key
          </label>
          <div className="dialog-actions">
            <button className="secondary-button" disabled={isSaving} onClick={onClose} type="button">
              取消
            </button>
            <button className="primary-button dialog-save-button" disabled={isLoading || isSaving} type="submit">
              <Save size={16} />
              {isSaving ? "保存中" : "保存"}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}

function HoldingImportControls({
  broker,
  brokerOptions,
  customBroker,
  state,
  onBrokerChange,
  onCustomBrokerChange,
  onFileChange,
  onRecognize
}: {
  broker: string;
  brokerOptions: string[];
  customBroker: string;
  state: ImportState;
  onBrokerChange: (value: string) => void;
  onCustomBrokerChange: (value: string) => void;
  onFileChange: (event: ChangeEvent<HTMLInputElement>) => void;
  onRecognize: () => void;
}) {
  const isCustomBroker = broker === "__custom__";
  return (
    <div className="import-controls holding-import-controls">
      <label>
        所在券商
        {isCustomBroker ? (
          <input
            autoFocus
            placeholder="输入券商名字"
            value={customBroker}
            onChange={(event) => onCustomBrokerChange(event.target.value)}
          />
        ) : (
          <select
            value={broker}
            onChange={(event) => onBrokerChange(event.target.value)}
          >
            <option value="">请选择券商</option>
            {brokerOptions.map((option) => (
              <option key={option} value={option}>
                {option}
              </option>
            ))}
            <option value="__custom__">其他券商</option>
          </select>
        )}
      </label>
      <label className="import-file-picker">
        上传持仓截图
        <input accept="image/*" onChange={onFileChange} type="file" />
      </label>
      <button className="primary-button import-run-button" disabled={state.isRecognizing || !state.file} onClick={onRecognize} type="button">
        <ImageUp size={16} />
        {state.isRecognizing ? "识别中" : "识别持仓"}
      </button>
    </div>
  );
}

function TradeImportControls({
  selectedStockId,
  state,
  stocks,
  onFileChange,
  onRecognize,
  onStockChange
}: {
  selectedStockId: number | null;
  state: ImportState;
  stocks: Stock[];
  onFileChange: (event: ChangeEvent<HTMLInputElement>) => void;
  onRecognize: () => void;
  onStockChange: (stockId: number | null) => void;
}) {
  return (
    <div className="import-controls trade-import-controls">
      <label>
        交易所属股票
        <select
          value={selectedStockId ?? ""}
          onChange={(event) => onStockChange(event.target.value ? Number(event.target.value) : null)}
        >
          <option value="">请选择股票</option>
          {stocks.map((stock) => (
            <option key={stock.id ?? stock.ts_code} value={stock.id ?? ""}>
              {stock.name} · {stock.ts_code}
            </option>
          ))}
        </select>
      </label>
      <label className="import-file-picker">
        上传交易截图
        <input accept="image/*" onChange={onFileChange} type="file" />
      </label>
      <button className="primary-button import-run-button" disabled={state.isRecognizing || !state.file} onClick={onRecognize} type="button">
        <ImageUp size={16} />
        {state.isRecognizing ? "识别中" : "识别交易"}
      </button>
    </div>
  );
}

function ImportPreview({
  applyResult,
  brokerLabel,
  cropBounds,
  onCropBoundsChange,
  previewUrl,
  rowCount,
  selectedCount
}: {
  applyResult: BrokerScreenshotApplyResponse | null;
  brokerLabel?: string | null;
  cropBounds: CropBounds;
  onCropBoundsChange: (bounds: CropBounds) => void;
  previewUrl: string | null;
  rowCount: number;
  selectedCount: number;
}) {
  const [activeEdge, setActiveEdge] = useState<keyof CropBounds | null>(null);
  const minSize = 0.04;

  function getPointerPosition(event: PointerEvent<HTMLDivElement>) {
    const rect = event.currentTarget.getBoundingClientRect();
    return {
      x: Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width)),
      y: Math.min(1, Math.max(0, (event.clientY - rect.top) / rect.height))
    };
  }

  function updateEdge(edge: keyof CropBounds, position: { x: number; y: number }) {
    const nextBounds = { ...cropBounds };
    if (edge === "left") {
      nextBounds.left = Math.min(position.x, cropBounds.right - minSize);
    } else if (edge === "right") {
      nextBounds.right = Math.max(position.x, cropBounds.left + minSize);
    } else if (edge === "top") {
      nextBounds.top = Math.min(position.y, cropBounds.bottom - minSize);
    } else {
      nextBounds.bottom = Math.max(position.y, cropBounds.top + minSize);
    }
    onCropBoundsChange({
      left: Math.max(0, nextBounds.left),
      top: Math.max(0, nextBounds.top),
      right: Math.min(1, nextBounds.right),
      bottom: Math.min(1, nextBounds.bottom)
    });
  }

  function startBoundaryDrag(edge: keyof CropBounds, event: PointerEvent<HTMLButtonElement>) {
    event.preventDefault();
    setActiveEdge(edge);
    event.currentTarget.parentElement?.setPointerCapture(event.pointerId);
  }

  function handleBoundaryPointerMove(event: PointerEvent<HTMLDivElement>) {
    if (!activeEdge) {
      return;
    }
    updateEdge(activeEdge, getPointerPosition(event));
  }

  function handleBoundaryPointerUp(event: PointerEvent<HTMLDivElement>) {
    if (activeEdge) {
      setActiveEdge(null);
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
  }

  return (
    <div className="import-preview-grid">
      <div className="import-image-preview">
        {previewUrl ? (
          <div className="import-boundary-workspace">
            <div
              className="import-boundary-frame"
              onPointerMove={handleBoundaryPointerMove}
              onPointerUp={handleBoundaryPointerUp}
            >
              <img alt="待识别截图预览" draggable={false} src={previewUrl} />
              <div
                className="import-boundary-selection"
                style={{
                  left: `${cropBounds.left * 100}%`,
                  top: `${cropBounds.top * 100}%`,
                  width: `${(cropBounds.right - cropBounds.left) * 100}%`,
                  height: `${(cropBounds.bottom - cropBounds.top) * 100}%`
                }}
              />
              {(["left", "right", "top", "bottom"] as Array<keyof CropBounds>).map((edge) => (
                <button
                  aria-label={`${edge} 边界`}
                  className={`import-boundary-line ${edge}`}
                  key={edge}
                  onPointerDown={(event) => startBoundaryDrag(edge, event)}
                  style={edge === "left" || edge === "right"
                    ? { left: `${cropBounds[edge] * 100}%` }
                    : { top: `${cropBounds[edge] * 100}%` }}
                  type="button"
                />
              ))}
            </div>
          </div>
        ) : (
          <div>
            <UploadCloud size={28} />
            <span>选择广发证券或招商证券 App 截图</span>
          </div>
        )}
      </div>
      <div className="import-status-panel">
        <div>
          <span>券商</span>
          <strong>{brokerLabel || "待识别"}</strong>
        </div>
        <div>
          <span>识别结果</span>
          <strong>{rowCount} 行</strong>
        </div>
        <div>
          <span>待导入</span>
          <strong>{selectedCount} 行</strong>
        </div>
        {applyResult ? (
          <div>
            <span>导入完成</span>
            <strong>{applyResult.imported} 成功 / {applyResult.skipped} 跳过</strong>
          </div>
        ) : null}
      </div>
    </div>
  );
}

function ImportRecognizeMessage({ error, durationMs }: { error: string | null; durationMs: number | null }) {
  if (error) {
    return (
      <p className="error-text">
        {error}
        {durationMs != null ? `，耗时 ${formatDuration(durationMs)}` : ""}
      </p>
    );
  }
  if (durationMs == null) {
    return null;
  }
  return <p className="import-recognize-meta">识别完成，耗时 {formatDuration(durationMs)}</p>;
}

function renderHoldingTable(
  rows: HoldingImportRow[],
  selectedRows: Set<string>,
  toggleRow: (rowId: string) => void,
  updateHolding: (rowId: string, patch: Partial<HoldingImportRow>) => void,
  broker: string
) {
  return (
    <div className="import-table-wrap">
      <table className="import-table">
        <thead>
          <tr>
            <th>导入</th>
            <th>股票</th>
            <th>数量</th>
            <th>成本</th>
            <th>持仓金额</th>
            <th>所在券商</th>
            <th>状态</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.row_id}>
              <td>
                <input
                  checked={selectedRows.has(row.row_id)}
                  disabled={!canSelectRow(row)}
                  onChange={() => toggleRow(row.row_id)}
                  type="checkbox"
                />
              </td>
              <td><strong>{getStockLabel(row.stock)}</strong><span>{row.stock_code || row.stock_name || "-"}</span></td>
              <td><input value={row.quantity ?? ""} onChange={(event) => updateHolding(row.row_id, { quantity: toNumber(event.target.value) })} /></td>
              <td><input value={row.average_cost ?? ""} onChange={(event) => updateHolding(row.row_id, { average_cost: toNumber(event.target.value) })} /></td>
              <td>{row.quantity != null && row.average_cost != null ? (row.quantity * row.average_cost).toFixed(2) : "-"}</td>
              <td><input value={row.broker ?? broker} onChange={(event) => updateHolding(row.row_id, { broker: event.target.value })} /></td>
              <td><span className={row.importable ? "import-state ready" : "import-state skipped"}>{row.importable ? `可导入 ${formatPercent(row.confidence)}` : row.skip_reason || "不可导入"}</span></td>
            </tr>
          ))}
          {rows.length === 0 ? (
            <tr><td colSpan={7}>上传截图并识别后，会在这里显示待确认的持仓信息。</td></tr>
          ) : null}
        </tbody>
      </table>
    </div>
  );
}

function renderTradeTable(
  rows: TradeImportRow[],
  selectedRows: Set<string>,
  toggleRow: (rowId: string) => void,
  updateTrade: (rowId: string, patch: Partial<TradeImportRow>) => void
) {
  return (
    <div className="import-table-wrap">
      <table className="import-table">
        <thead>
          <tr>
            <th>导入</th>
            <th>股票</th>
            <th>日期</th>
            <th>方向</th>
            <th>价格</th>
            <th>数量</th>
            <th>金额</th>
            <th>费用</th>
            <th>状态</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.row_id}>
              <td>
                <input
                  checked={selectedRows.has(row.row_id)}
                  disabled={!canSelectRow(row)}
                  onChange={() => toggleRow(row.row_id)}
                  type="checkbox"
                />
              </td>
              <td><strong>{getStockLabel(row.stock)}</strong><span>{row.stock_code || row.stock_name || "-"}</span></td>
              <td><input value={row.trade_date ?? ""} onChange={(event) => updateTrade(row.row_id, { trade_date: event.target.value })} /></td>
              <td>
                <select value={row.trade_type ?? ""} onChange={(event) => updateTrade(row.row_id, { trade_type: event.target.value as TradeImportRow["trade_type"] })}>
                  <option value="">-</option>
                  <option value="buy">买入</option>
                  <option value="sell">卖出</option>
                </select>
              </td>
              <td><input value={row.price ?? ""} onChange={(event) => updateTrade(row.row_id, { price: toNumber(event.target.value) })} /></td>
              <td><input value={row.quantity ?? ""} onChange={(event) => updateTrade(row.row_id, { quantity: toNumber(event.target.value) })} /></td>
              <td><input value={row.amount ?? ""} onChange={(event) => updateTrade(row.row_id, { amount: toNumber(event.target.value) })} /></td>
              <td><input value={row.fee ?? ""} onChange={(event) => updateTrade(row.row_id, { fee: toNumber(event.target.value) ?? 0 })} /></td>
              <td><span className={row.importable ? "import-state ready" : "import-state skipped"}>{row.importable ? `可导入 ${formatPercent(row.confidence)}` : row.skip_reason || "不可导入"}</span></td>
            </tr>
          ))}
          {rows.length === 0 ? (
            <tr><td colSpan={9}>选择股票、上传截图并识别后，会在这里显示待确认的交易记录。</td></tr>
          ) : null}
        </tbody>
      </table>
    </div>
  );
}
