import { useEffect, useMemo, useState } from "react";
import { Eye, FileText, Trash2, X } from "lucide-react";
import { PageHeader } from "../components/PageHeader";
import {
  createPreliminaryReport,
  deleteReport,
  listReports,
  listStocks,
  type Report,
  type Stock
} from "../services/api";

function formatDateTime(value?: string | null) {
  if (!value) {
    return "-";
  }
  const date = parseBackendDate(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit"
  }).format(date);
}

function parseBackendDate(value: string) {
  const hasTimezone = /(?:z|[+-]\d{2}:?\d{2})$/i.test(value);
  return new Date(hasTimezone ? value : `${value}Z`);
}

function reportTypeLabel(value: string) {
  const labels: Record<string, string> = {
    stock_preliminary: "初步报告",
    pre_market: "盘前报告",
    midday: "午间报告",
    post_market: "盘后报告",
    event: "事件报告"
  };
  return labels[value] ?? value;
}

function reportStatusLabel(value: Report["status"]) {
  const labels: Record<Report["status"], string> = {
    generating: "生成中",
    completed: "已完成",
    failed: "失败"
  };
  return labels[value];
}

function stockOptionLabel(stock: Stock) {
  return `${stock.name}（${stock.ts_code}）`;
}

function ReportPreviewDialog({ report, onClose }: { report: Report | null; onClose: () => void }) {
  if (!report) {
    return null;
  }
  return (
    <div className="dialog-backdrop" role="presentation">
      <section className="stock-profile-dialog report-preview-dialog" role="dialog" aria-modal="true" aria-label="初步报告详情">
        <header className="dialog-header">
          <div>
            <h2>查看初步报告</h2>
            <span>{report.title} · {formatDateTime(report.generated_at)}</span>
          </div>
          <button className="icon-button" onClick={onClose} title="关闭" type="button">
            <X size={18} />
          </button>
        </header>
        <div className="stock-profile-content report-preview-content">
          <pre className="report-markdown-preview">{report.content_markdown || "该报告暂无内容。"}</pre>
        </div>
      </section>
    </div>
  );
}

export function ReportsPage() {
  const [stocks, setStocks] = useState<Stock[]>([]);
  const [reports, setReports] = useState<Report[]>([]);
  const [selectedStockId, setSelectedStockId] = useState<number | null>(null);
  const [selectedReport, setSelectedReport] = useState<Report | null>(null);
  const [isLoadingStocks, setIsLoadingStocks] = useState(false);
  const [isLoadingReports, setIsLoadingReports] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);
  const [deletingReportId, setDeletingReportId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const selectedStock = useMemo(
    () => stocks.find((stock) => stock.id === selectedStockId) ?? null,
    [selectedStockId, stocks]
  );

  async function loadReports() {
    setIsLoadingReports(true);
    try {
      setReports(await listReports());
    } finally {
      setIsLoadingReports(false);
    }
  }

  useEffect(() => {
    let isCancelled = false;
    setIsLoadingStocks(true);
    setError(null);
    void listStocks()
      .then((items) => {
        if (isCancelled) {
          return;
        }
        setStocks(items);
        setSelectedStockId((current) => current ?? items[0]?.id ?? null);
      })
      .catch((err) => {
        if (!isCancelled) {
          setError(err instanceof Error ? err.message : "无法加载关注池股票");
        }
      })
      .finally(() => {
        if (!isCancelled) {
          setIsLoadingStocks(false);
        }
      });
    void loadReports().catch((err) => {
      if (!isCancelled) {
        setError(err instanceof Error ? err.message : "无法加载报告列表");
      }
    });
    return () => {
      isCancelled = true;
    };
  }, []);

  async function handleGeneratePreliminaryReport() {
    if (!selectedStockId) {
      return;
    }
    setIsGenerating(true);
    setError(null);
    try {
      const report = await createPreliminaryReport(selectedStockId);
      setReports((items) => [report, ...items]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "生成初步报告失败");
    } finally {
      setIsGenerating(false);
    }
  }

  async function handleDeleteReport(report: Report) {
    if (!window.confirm(`删除「${report.title}」？`)) {
      return;
    }
    setDeletingReportId(report.id);
    setError(null);
    try {
      await deleteReport(report.id);
      setReports((items) => items.filter((item) => item.id !== report.id));
      setSelectedReport((current) => (current?.id === report.id ? null : current));
    } catch (err) {
      setError(err instanceof Error ? err.message : "删除报告失败");
    } finally {
      setDeletingReportId(null);
    }
  }

  return (
    <>
      <PageHeader title="报告" eyebrow="个股初步报告与后续最终报告归档" />
      <section className="panel report-generator-panel">
        <div>
          <h2>生成报告</h2>
          <span>{selectedStock ? stockOptionLabel(selectedStock) : isLoadingStocks ? "加载关注池中" : "请选择股票"}</span>
        </div>
        <div className="report-generator-controls">
          <select
            aria-label="选择股票"
            disabled={isLoadingStocks || stocks.length === 0 || isGenerating}
            onChange={(event) => setSelectedStockId(Number(event.target.value) || null)}
            value={selectedStockId ?? ""}
          >
            {stocks.map((stock) => (
              <option key={stock.id ?? stock.ts_code} value={stock.id}>
                {stockOptionLabel(stock)}
              </option>
            ))}
          </select>
          <button
            className="primary-button"
            disabled={!selectedStockId || isGenerating}
            onClick={() => void handleGeneratePreliminaryReport()}
            type="button"
          >
            <FileText size={16} />
            {isGenerating ? "生成中" : "生成初步报告"}
          </button>
        </div>
      </section>
      {error ? <p className="error-text">{error}</p> : null}
      <section className="report-list">
        {reports.map((report) => (
          <article className="report-card" key={report.id}>
            <div className="report-card-status">
              <span>{reportTypeLabel(report.report_type)}</span>
              <small>{formatDateTime(report.generated_at)} · {reportStatusLabel(report.status)}</small>
            </div>
            <div className="report-card-body">
              <h2>{report.title}</h2>
              <p>{report.summary || "暂无摘要。"}</p>
            </div>
            <div className="report-card-actions">
              <button className="secondary-button" onClick={() => setSelectedReport(report)} type="button">
                <Eye size={15} />
                查看初步报告
              </button>
              <button className="secondary-button" disabled type="button">
                生成最终报告
              </button>
              <button className="secondary-button" disabled type="button">
                查看最终报告
              </button>
              <button
                className="secondary-button danger-button"
                disabled={deletingReportId === report.id}
                onClick={() => void handleDeleteReport(report)}
                type="button"
              >
                <Trash2 size={15} />
                {deletingReportId === report.id ? "删除中" : "删除"}
              </button>
            </div>
          </article>
        ))}
        {!isLoadingReports && reports.length === 0 ? (
          <div className="empty-state">暂无报告记录</div>
        ) : null}
        {isLoadingReports ? <div className="empty-state">加载报告中</div> : null}
      </section>
      <ReportPreviewDialog report={selectedReport} onClose={() => setSelectedReport(null)} />
    </>
  );
}
