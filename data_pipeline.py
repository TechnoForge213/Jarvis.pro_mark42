"""
JARVIS Data Pipeline — ETL for CSV/JSON/Excel data processing.

Read → Transform → Output with optional chart generation.
"""
import asyncio
import csv
import io
import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger(__name__)


class DataPipeline:
    """
    ETL pipeline: read data from various formats, apply transformations,
    and output to files or charts.
    """

    def __init__(self, memory_manager=None):
        self.memory = memory_manager
        self.output_dir = Path(os.getenv("DATA_OUTPUT_DIR", "data_output"))
        self.output_dir.mkdir(parents=True, exist_ok=True)

    # ---- Read ---------------------------------------------------------------

    async def read_data(self, source: str, format: str = "auto") -> Dict[str, Any]:
        """Read data from a file source."""
        try:
            p = Path(source)
            if not p.is_file():
                return {"success": False, "error": f"File not found: {source}"}

            if format == "auto":
                format = p.suffix.lstrip(".").lower()

            if format == "csv":
                data = await self._read_csv(p)
            elif format == "json":
                data = await self._read_json(p)
            elif format in ("xlsx", "xls"):
                data = await self._read_excel(p)
            else:
                return {"success": False, "error": f"Unsupported format: {format}"}

            return {
                "success": True,
                "data": data,
                "rows": len(data),
                "columns": list(data[0].keys()) if data else [],
                "source": str(p),
            }

        except Exception as e:
            return {"success": False, "error": str(e)}

    async def _read_csv(self, p: Path) -> List[Dict]:
        text = p.read_text(encoding="utf-8", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        return list(reader)

    async def _read_json(self, p: Path) -> List[Dict]:
        raw = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(raw, list):
            return raw
        if isinstance(raw, dict):
            return [raw]
        return [{"value": raw}]

    async def _read_excel(self, p: Path) -> List[Dict]:
        try:
            from openpyxl import load_workbook
        except ImportError:
            raise RuntimeError("openpyxl required for Excel — pip install openpyxl")

        wb = load_workbook(str(p), read_only=True)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            return []
        headers = [str(h or f"col_{i}") for i, h in enumerate(rows[0])]
        return [dict(zip(headers, row)) for row in rows[1:]]

    # ---- Transform ----------------------------------------------------------

    async def transform(
        self,
        data: List[Dict],
        operations: List[Dict],
    ) -> Dict[str, Any]:
        """
        Apply transformations to data.

        Operations:
          - {"type": "filter", "column": "age", "op": ">", "value": 18}
          - {"type": "sort", "column": "name", "order": "asc"}
          - {"type": "select", "columns": ["name", "email"]}
          - {"type": "aggregate", "column": "amount", "func": "sum"}
          - {"type": "rename", "old": "col1", "new": "Name"}
          - {"type": "deduplicate", "column": "email"}
        """
        try:
            result = list(data)

            for op in operations:
                op_type = op.get("type", "")

                if op_type == "filter":
                    result = self._filter(result, op)
                elif op_type == "sort":
                    col = op.get("column", "")
                    rev = op.get("order", "asc").lower() == "desc"
                    result = sorted(result, key=lambda r: r.get(col, ""), reverse=rev)
                elif op_type == "select":
                    cols = op.get("columns", [])
                    result = [{c: r.get(c) for c in cols} for r in result]
                elif op_type == "rename":
                    old_name, new_name = op.get("old", ""), op.get("new", "")
                    for r in result:
                        if old_name in r:
                            r[new_name] = r.pop(old_name)
                elif op_type == "deduplicate":
                    col = op.get("column", "")
                    seen = set()
                    deduped = []
                    for r in result:
                        val = r.get(col)
                        if val not in seen:
                            seen.add(val)
                            deduped.append(r)
                    result = deduped

            return {"success": True, "data": result, "rows": len(result)}

        except Exception as e:
            return {"success": False, "error": str(e)}

    def _filter(self, data: List[Dict], op: Dict) -> List[Dict]:
        col = op.get("column", "")
        comparator = op.get("op", "==")
        value = op.get("value")

        def _coerce(v):
            try:
                return float(v)
            except (ValueError, TypeError):
                return v

        ops = {
            "==": lambda a, b: a == b,
            "!=": lambda a, b: a != b,
            ">": lambda a, b: _coerce(a) > _coerce(b),
            "<": lambda a, b: _coerce(a) < _coerce(b),
            ">=": lambda a, b: _coerce(a) >= _coerce(b),
            "<=": lambda a, b: _coerce(a) <= _coerce(b),
            "contains": lambda a, b: str(b).lower() in str(a).lower(),
        }

        cmp = ops.get(comparator, ops["=="])
        return [r for r in data if cmp(r.get(col), value)]

    # ---- Aggregate ----------------------------------------------------------

    async def aggregate(
        self,
        data: List[Dict],
        column: str,
        func: str = "sum",
    ) -> Dict[str, Any]:
        """Aggregate a numeric column."""
        try:
            values = []
            for r in data:
                try:
                    values.append(float(r.get(column, 0)))
                except (ValueError, TypeError):
                    pass

            if not values:
                return {"success": False, "error": f"No numeric values in column '{column}'"}

            result_value = {
                "sum": sum(values),
                "avg": sum(values) / len(values),
                "min": min(values),
                "max": max(values),
                "count": len(values),
            }.get(func, sum(values))

            return {
                "success": True,
                "column": column,
                "function": func,
                "result": result_value,
                "sample_size": len(values),
            }

        except Exception as e:
            return {"success": False, "error": str(e)}

    # ---- Output -------------------------------------------------------------

    async def write_data(
        self,
        data: List[Dict],
        filename: str,
        format: str = "csv",
    ) -> Dict[str, Any]:
        """Write processed data to a file."""
        try:
            path = self.output_dir / filename

            if format == "csv":
                if not data:
                    return {"success": False, "error": "No data to write"}
                with open(path, "w", newline="", encoding="utf-8") as f:
                    writer = csv.DictWriter(f, fieldnames=data[0].keys())
                    writer.writeheader()
                    writer.writerows(data)

            elif format == "json":
                path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")

            else:
                return {"success": False, "error": f"Unsupported output format: {format}"}

            return {"success": True, "path": str(path), "rows": len(data), "format": format}

        except Exception as e:
            return {"success": False, "error": str(e)}

    # ---- Chart generation ---------------------------------------------------

    async def generate_chart(
        self,
        data: List[Dict],
        x_column: str,
        y_column: str,
        chart_type: str = "bar",
        title: str = "Chart",
        filename: str = "chart.png",
    ) -> Dict[str, Any]:
        """Generate a chart from data using matplotlib."""
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
        except ImportError:
            return {"success": False, "error": "matplotlib required — pip install matplotlib"}

        try:
            x_vals = [r.get(x_column, "") for r in data]
            y_vals = []
            for r in data:
                try:
                    y_vals.append(float(r.get(y_column, 0)))
                except (ValueError, TypeError):
                    y_vals.append(0)

            fig, ax = plt.subplots(figsize=(10, 6))

            if chart_type == "bar":
                ax.bar(range(len(x_vals)), y_vals, color="#2F5496")
                ax.set_xticks(range(len(x_vals)))
                ax.set_xticklabels(x_vals, rotation=45, ha="right")
            elif chart_type == "line":
                ax.plot(range(len(x_vals)), y_vals, marker="o", color="#2F5496")
                ax.set_xticks(range(len(x_vals)))
                ax.set_xticklabels(x_vals, rotation=45, ha="right")
            elif chart_type == "pie":
                ax.pie(y_vals, labels=x_vals, autopct="%1.1f%%")
            elif chart_type == "scatter":
                ax.scatter(range(len(x_vals)), y_vals, color="#2F5496")

            ax.set_title(title, fontsize=14, fontweight="bold")
            ax.set_xlabel(x_column)
            ax.set_ylabel(y_column)
            plt.tight_layout()

            path = self.output_dir / filename
            fig.savefig(str(path), dpi=150)
            plt.close(fig)

            return {"success": True, "path": str(path), "chart_type": chart_type}

        except Exception as e:
            return {"success": False, "error": str(e)}
