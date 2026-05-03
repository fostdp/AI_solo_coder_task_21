#!/usr/bin/env python3
import argparse
import os
import subprocess
import sys
from datetime import datetime, timedelta
from collections import defaultdict

try:
    from xhtml2pdf import pisa
    XHTML2PDF_AVAILABLE = True
except ImportError:
    XHTML2PDF_AVAILABLE = False


def parse_args():
    parser = argparse.ArgumentParser(
        description="Git 提交频次可视化工具 - 分析 Git 仓库提交记录并生成 HTML/PDF 报告"
    )
    parser.add_argument(
        "repo_path", 
        nargs="?", 
        help="本地 Git 仓库路径（单个仓库模式）",
        default=None
    )
    parser.add_argument(
        "--repo",
        "-r",
        action="append",
        dest="repos",
        help="本地 Git 仓库路径（可多次使用，多仓库对比模式）",
        default=[],
    )
    parser.add_argument(
        "--since",
        type=str,
        help="开始日期 (格式: YYYY-MM-DD)，默认是三个月前",
        default=None,
    )
    parser.add_argument(
        "--until",
        type=str,
        help="结束日期 (格式: YYYY-MM-DD)，默认是今天",
        default=None,
    )
    parser.add_argument(
        "--output",
        "-o",
        type=str,
        help="输出文件路径（不含扩展名），默认是当前目录的 git-stats",
        default="git-stats",
    )
    parser.add_argument(
        "--format",
        "-f",
        type=str,
        choices=["html", "pdf", "both"],
        default="html",
        help="输出格式: html (默认), pdf, 或 both",
    )
    parser.add_argument(
        "--compare",
        "-c",
        action="store_true",
        help="强制进入多仓库对比模式（即使只有一个仓库）",
    )
    return parser.parse_args()


def validate_date(date_str, param_name):
    if date_str is None:
        return None
    try:
        return datetime.strptime(date_str, "%Y-%m-%d")
    except ValueError:
        print(f"错误: {param_name} 参数格式无效，请使用 YYYY-MM-DD 格式", file=sys.stderr)
        sys.exit(1)


def validate_repo_path(repo_path):
    if not os.path.exists(repo_path):
        print(f"错误: 仓库路径不存在: {repo_path}", file=sys.stderr)
        sys.exit(1)
    
    if not os.path.isdir(repo_path):
        print(f"错误: 路径不是目录: {repo_path}", file=sys.stderr)
        sys.exit(1)
    
    git_dir = os.path.join(repo_path, ".git")
    if not os.path.exists(git_dir) or not os.path.isdir(git_dir):
        print(f"错误: 目录不是有效的 Git 仓库: {repo_path}", file=sys.stderr)
        sys.exit(1)
    
    return os.path.abspath(repo_path)


def get_repo_name(repo_path):
    return os.path.basename(os.path.abspath(repo_path))


def get_default_dates():
    today = datetime.now()
    three_months_ago = today - timedelta(days=90)
    return three_months_ago.strftime("%Y-%m-%d"), today.strftime("%Y-%m-%d")


def run_git_log(repo_path, since, until):
    git_cmd = [
        "git",
        "log",
        "--pretty=format:%ad|%an",
        "--date=format:%Y-%m-%d",
        f"--since={since}",
        f"--until={until}",
    ]

    try:
        result = subprocess.run(
            git_cmd,
            cwd=repo_path,
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.strip().split("\n") if result.stdout.strip() else []
    except subprocess.CalledProcessError as e:
        print(f"Git 命令执行失败: {e.stderr}", file=sys.stderr)
        sys.exit(1)
    except FileNotFoundError:
        print(f"未找到 Git 命令，请确保 Git 已安装并在 PATH 中", file=sys.stderr)
        sys.exit(1)


def parse_commits(commits):
    daily_counts = defaultdict(int)
    author_counts = defaultdict(int)

    for line in commits:
        if not line:
            continue
        parts = line.split("|", 1)
        if len(parts) == 2:
            date, author = parts
            daily_counts[date] += 1
            author_counts[author] += 1

    return dict(daily_counts), dict(author_counts)


def analyze_repo(repo_path, since, until):
    repo_path = validate_repo_path(repo_path)
    repo_name = get_repo_name(repo_path)
    
    print(f"🔍 正在分析仓库: {repo_name} ({repo_path})")
    commits = run_git_log(repo_path, since, until)
    daily_counts, author_counts = parse_commits(commits)
    
    total_commits = sum(daily_counts.values())
    days_with_commits = len([v for v in daily_counts.values() if v > 0])
    author_count = len(author_counts)
    max_daily = max(daily_counts.values()) if daily_counts else 0
    
    return {
        "name": repo_name,
        "path": repo_path,
        "daily_counts": daily_counts,
        "author_counts": author_counts,
        "total_commits": total_commits,
        "days_with_commits": days_with_commits,
        "author_count": author_count,
        "max_daily": max_daily,
        "commit_count": len(commits),
    }


def generate_fallback_tables(daily_counts, author_counts):
    sorted_dates = sorted(daily_counts.items())
    sorted_authors = sorted(author_counts.items(), key=lambda x: x[1], reverse=True)
    
    daily_rows = "".join([
        f"<tr><td>{date}</td><td>{count}</td></tr>"
        for date, count in sorted_dates
    ])
    
    total = sum(author_counts.values())
    author_rows = "".join([
        f"<tr><td>{author}</td><td>{count}</td><td>{round(count/total*100, 1) if total > 0 else 0}%</td></tr>"
        for author, count in sorted_authors
    ])
    
    return f'''
    <div id="fallback-content" style="display: none;">
        <div class="warning-box" style="background: #fff3cd; border: 1px solid #ffc107; border-radius: 8px; padding: 16px; margin-bottom: 20px; color: #856404;">
            <strong>⚠️ 警告:</strong> Chart.js 库加载失败（可能是离线环境）。以下是数据表格形式的报告。
        </div>
        <div class="charts-container">
            <div class="chart-wrapper">
                <h2>📈 每日提交次数</h2>
                <div style="max-height: 400px; overflow-y: auto;">
                    <table style="width: 100%; border-collapse: collapse;">
                        <thead>
                            <tr style="background: #f8f9fa;">
                                <th style="padding: 10px; text-align: left; border-bottom: 2px solid #dee2e6;">日期</th>
                                <th style="padding: 10px; text-align: center; border-bottom: 2px solid #dee2e6;">提交次数</th>
                            </tr>
                        </thead>
                        <tbody>
                            {daily_rows}
                        </tbody>
                    </table>
                </div>
            </div>
            <div class="chart-wrapper">
                <h2>🥧 提交者贡献占比</h2>
                <div style="max-height: 400px; overflow-y: auto;">
                    <table style="width: 100%; border-collapse: collapse;">
                        <thead>
                            <tr style="background: #f8f9fa;">
                                <th style="padding: 10px; text-align: left; border-bottom: 2px solid #dee2e6;">提交者</th>
                                <th style="padding: 10px; text-align: center; border-bottom: 2px solid #dee2e6;">提交次数</th>
                                <th style="padding: 10px; text-align: center; border-bottom: 2px solid #dee2e6;">占比</th>
                            </tr>
                        </thead>
                        <tbody>
                            {author_rows}
                        </tbody>
                    </table>
                </div>
            </div>
        </div>
    </div>
    '''


def generate_single_repo_html(repo_data, since, until):
    daily_counts = repo_data["daily_counts"]
    author_counts = repo_data["author_counts"]
    repo_path = repo_data["path"]
    
    sorted_dates = sorted(daily_counts.keys())
    sorted_authors = sorted(
        author_counts.items(), key=lambda x: x[1], reverse=True
    )

    total_commits = repo_data["total_commits"]
    days_with_commits = repo_data["days_with_commits"]

    chart_labels = [f'"{date}"' for date in sorted_dates]
    chart_data = [str(daily_counts.get(date, 0)) for date in sorted_dates]

    pie_labels = [f'"{author}"' for author, _ in sorted_authors]
    pie_data = [str(count) for _, count in sorted_authors]

    colors = [
        "#FF6384",
        "#36A2EB",
        "#FFCE56",
        "#4BC0C0",
        "#9966FF",
        "#FF9F40",
        "#FF6384",
        "#C9CBCF",
    ]
    background_colors = [colors[i % len(colors)] for i in range(len(sorted_authors))]

    fallback_tables = generate_fallback_tables(daily_counts, author_counts)

    html_content = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Git 提交统计报告 - {repo_data['name']}</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 40px 20px;
        }}
        .container {{
            max-width: 1200px;
            margin: 0 auto;
        }}
        .header {{
            text-align: center;
            color: white;
            margin-bottom: 40px;
        }}
        .header h1 {{
            font-size: 2.5rem;
            margin-bottom: 10px;
            text-shadow: 2px 2px 4px rgba(0,0,0,0.2);
        }}
        .header .date-range {{
            font-size: 1.1rem;
            opacity: 0.9;
        }}
        .header .repo-path {{
            font-size: 0.95rem;
            opacity: 0.8;
            margin-top: 5px;
            font-family: monospace;
        }}
        .stats-cards {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 20px;
            margin-bottom: 40px;
        }}
        .card {{
            background: white;
            border-radius: 16px;
            padding: 24px;
            text-align: center;
            box-shadow: 0 10px 30px rgba(0,0,0,0.1);
            transition: transform 0.3s ease;
        }}
        .card:hover {{
            transform: translateY(-5px);
        }}
        .card .value {{
            font-size: 2.5rem;
            font-weight: bold;
            color: #667eea;
        }}
        .card .label {{
            color: #666;
            margin-top: 8px;
            font-size: 0.95rem;
        }}
        .charts-container {{
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 30px;
        }}
        @media (max-width: 900px) {{
            .charts-container {{
                grid-template-columns: 1fr;
            }}
        }}
        .chart-wrapper {{
            background: white;
            border-radius: 16px;
            padding: 24px;
            box-shadow: 0 10px 30px rgba(0,0,0,0.1);
        }}
        .chart-wrapper h2 {{
            color: #333;
            margin-bottom: 20px;
            font-size: 1.3rem;
            border-bottom: 2px solid #f0f0f0;
            padding-bottom: 10px;
        }}
        .chart-container {{
            position: relative;
            height: 400px;
        }}
        .footer {{
            text-align: center;
            color: rgba(255,255,255,0.7);
            margin-top: 40px;
            font-size: 0.9rem;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>📊 Git 提交统计报告</h1>
            <div class="date-range">统计周期: {since} 至 {until}</div>
            <div class="repo-path">仓库: {repo_path}</div>
        </div>

        <div class="stats-cards">
            <div class="card">
                <div class="value">{total_commits}</div>
                <div class="label">总提交数</div>
            </div>
            <div class="card">
                <div class="value">{days_with_commits}</div>
                <div class="label">有提交的天数</div>
            </div>
            <div class="card">
                <div class="value">{repo_data['author_count']}</div>
                <div class="label">贡献者人数</div>
            </div>
            <div class="card">
                <div class="value">{repo_data['max_daily']}</div>
                <div class="label">单日最高提交</div>
            </div>
        </div>

        <div id="chart-content">
            <div class="charts-container">
                <div class="chart-wrapper">
                    <h2>📈 每日提交次数</h2>
                    <div class="chart-container">
                        <canvas id="dailyChart"></canvas>
                    </div>
                </div>

                <div class="chart-wrapper">
                    <h2>🥧 提交者贡献占比</h2>
                    <div class="chart-container">
                        <canvas id="authorChart"></canvas>
                    </div>
                </div>
            </div>
        </div>

        {fallback_tables}

        <div class="footer">
            报告生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
        </div>
    </div>

    <script>
        function initCharts() {{
            if (typeof Chart === 'undefined') {{
                document.getElementById('chart-content').style.display = 'none';
                document.getElementById('fallback-content').style.display = 'block';
                return;
            }}

            const dailyCtx = document.getElementById('dailyChart').getContext('2d');
            new Chart(dailyCtx, {{
                type: 'bar',
                data: {{
                    labels: [{', '.join(chart_labels)}],
                    datasets: [{{
                        label: '提交次数',
                        data: [{', '.join(chart_data)}],
                        backgroundColor: 'rgba(102, 126, 234, 0.8)',
                        borderColor: 'rgba(102, 126, 234, 1)',
                        borderWidth: 1,
                        borderRadius: 4
                    }}]
                }},
                options: {{
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {{
                        legend: {{ display: false }},
                        tooltip: {{
                            backgroundColor: 'rgba(0, 0, 0, 0.8)',
                            padding: 12
                        }}
                    }},
                    scales: {{
                        y: {{
                            beginAtZero: true,
                            ticks: {{ stepSize: 1 }},
                            grid: {{ color: 'rgba(0, 0, 0, 0.05)' }}
                        }},
                        x: {{ grid: {{ display: false }} }}
                    }}
                }}
            }});

            const authorCtx = document.getElementById('authorChart').getContext('2d');
            new Chart(authorCtx, {{
                type: 'pie',
                data: {{
                    labels: [{', '.join(pie_labels)}],
                    datasets: [{{
                        data: [{', '.join(pie_data)}],
                        backgroundColor: [{', '.join([f'"{c}"' for c in background_colors])}],
                        borderWidth: 2,
                        borderColor: '#fff'
                    }}]
                }},
                options: {{
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {{
                        legend: {{
                            position: 'right',
                            labels: {{ padding: 15, font: {{ size: 12 }} }}
                        }},
                        tooltip: {{
                            backgroundColor: 'rgba(0, 0, 0, 0.8)',
                            padding: 12,
                            callbacks: {{
                                label: function(context) {{
                                    const label = context.label || '';
                                    const value = context.raw || 0;
                                    const total = context.dataset.data.reduce((a, b) => a + b, 0);
                                    const percentage = Math.round((value / total) * 100);
                                    return ` ${{label}}: ${{value}} 次 (${{percentage}}%)`;
                                }}
                            }}
                        }}
                    }}
                }}
            }});
        }}

        if (document.readyState === 'loading') {{
            document.addEventListener('DOMContentLoaded', initCharts);
        }} else {{
            initCharts();
        }}
    </script>
</body>
</html>
"""

    return html_content


def get_all_dates(repos_data):
    all_dates = set()
    for repo in repos_data:
        all_dates.update(repo["daily_counts"].keys())
    return sorted(all_dates)


def generate_compare_html(repos_data, since, until):
    all_dates = get_all_dates(repos_data)
    total_repos = len(repos_data)
    
    repo_colors = [
        "#FF6384",
        "#36A2EB",
        "#FFCE56",
        "#4BC0C0",
        "#9966FF",
        "#FF9F40",
        "#C9CBCF",
        "#E7E9ED",
    ]
    
    date_labels = [f'"{date}"' for date in all_dates]
    
    datasets = []
    for i, repo in enumerate(repos_data):
        color = repo_colors[i % len(repo_colors)]
        data = [str(repo["daily_counts"].get(date, 0)) for date in all_dates]
        datasets.append(f"""{{
                label: '{repo['name']}',
                data: [{', '.join(data)}],
                backgroundColor: '{color}80',
                borderColor: '{color}',
                borderWidth: 2,
                borderRadius: 4
            }}""")
    
    summary_rows = []
    for i, repo in enumerate(repos_data):
        color = repo_colors[i % len(repo_colors)]
        summary_rows.append(f"""
            <tr>
                <td style="padding: 12px; text-align: left; border-bottom: 1px solid #dee2e6;">
                    <span style="display: inline-block; width: 12px; height: 12px; background: {color}; border-radius: 2px; margin-right: 8px;"></span>
                    {repo['name']}
                </td>
                <td style="padding: 12px; text-align: center; border-bottom: 1px solid #dee2e6; font-weight: bold; color: #667eea;">{repo['total_commits']}</td>
                <td style="padding: 12px; text-align: center; border-bottom: 1px solid #dee2e6;">{repo['days_with_commits']}</td>
                <td style="padding: 12px; text-align: center; border-bottom: 1px solid #dee2e6;">{repo['author_count']}</td>
                <td style="padding: 12px; text-align: center; border-bottom: 1px solid #dee2e6;">{repo['max_daily']}</td>
            </tr>""")
    
    total_commits_all = sum(r["total_commits"] for r in repos_data)
    total_authors_all = len(set(a for r in repos_data for a in r["author_counts"].keys()))
    
    author_data = []
    for i, repo in enumerate(repos_data):
        color = repo_colors[i % len(repo_colors)]
        author_data.append(f"""{{
            label: '{repo['name']}',
            data: [{repo['total_commits']}],
            backgroundColor: '{color}80',
            borderColor: '{color}',
            borderWidth: 2
        }}""")

    html_content = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Git 仓库对比报告</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%);
            min-height: 100vh;
            padding: 40px 20px;
        }}
        .container {{
            max-width: 1400px;
            margin: 0 auto;
        }}
        .header {{
            text-align: center;
            color: white;
            margin-bottom: 40px;
        }}
        .header h1 {{
            font-size: 2.5rem;
            margin-bottom: 10px;
            text-shadow: 2px 2px 4px rgba(0,0,0,0.2);
        }}
        .header .date-range {{
            font-size: 1.1rem;
            opacity: 0.9;
        }}
        .header .repo-count {{
            font-size: 1rem;
            opacity: 0.8;
            margin-top: 5px;
        }}
        .summary-cards {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 20px;
            margin-bottom: 40px;
        }}
        .card {{
            background: white;
            border-radius: 16px;
            padding: 24px;
            text-align: center;
            box-shadow: 0 10px 30px rgba(0,0,0,0.1);
        }}
        .card .value {{
            font-size: 2.5rem;
            font-weight: bold;
            color: #11998e;
        }}
        .card .label {{
            color: #666;
            margin-top: 8px;
            font-size: 0.95rem;
        }}
        .detail-section {{
            background: white;
            border-radius: 16px;
            padding: 24px;
            margin-bottom: 30px;
            box-shadow: 0 10px 30px rgba(0,0,0,0.1);
        }}
        .detail-section h2 {{
            color: #333;
            margin-bottom: 20px;
            font-size: 1.3rem;
            border-bottom: 2px solid #f0f0f0;
            padding-bottom: 10px;
        }}
        .detail-section h3 {{
            color: #555;
            margin: 20px 0 15px 0;
            font-size: 1.1rem;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
        }}
        th {{
            background: #f8f9fa;
            padding: 12px;
            text-align: center;
            font-weight: 600;
            border-bottom: 2px solid #dee2e6;
            color: #495057;
        }}
        tr:hover {{
            background: #f8f9fa;
        }}
        .chart-container {{
            position: relative;
            height: 400px;
            margin-top: 20px;
        }}
        .charts-grid {{
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 30px;
        }}
        @media (max-width: 900px) {{
            .charts-grid {{
                grid-template-columns: 1fr;
            }}
        }}
        .fallback-warning {{
            background: #fff3cd;
            border: 1px solid #ffc107;
            border-radius: 8px;
            padding: 16px;
            margin-bottom: 20px;
            color: #856404;
        }}
        .footer {{
            text-align: center;
            color: rgba(255,255,255,0.7);
            margin-top: 40px;
            font-size: 0.9rem;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>📊 Git 仓库对比报告</h1>
            <div class="date-range">统计周期: {since} 至 {until}</div>
            <div class="repo-count">对比仓库数: {total_repos} 个</div>
        </div>

        <div class="summary-cards">
            <div class="card">
                <div class="value">{total_commits_all}</div>
                <div class="label">总提交数（所有仓库）</div>
            </div>
            <div class="card">
                <div class="value">{total_repos}</div>
                <div class="label">对比仓库数</div>
            </div>
            <div class="card">
                <div class="value">{total_authors_all}</div>
                <div class="label">总贡献者数</div>
            </div>
            <div class="card">
                <div class="value">{len(all_dates)}</div>
                <div class="label">统计天数</div>
            </div>
        </div>

        <div id="chart-content">
            <div class="detail-section">
                <h2>📋 仓库对比摘要</h2>
                <table>
                    <thead>
                        <tr>
                            <th style="text-align: left;">仓库名称</th>
                            <th>总提交数</th>
                            <th>活跃天数</th>
                            <th>贡献者数</th>
                            <th>单日最高</th>
                        </tr>
                    </thead>
                    <tbody>
                        {"".join(summary_rows)}
                    </tbody>
                </table>
            </div>

            <div class="charts-grid">
                <div class="detail-section">
                    <h2>📈 每日提交趋势对比</h2>
                    <div class="chart-container">
                        <canvas id="trendChart"></canvas>
                    </div>
                </div>

                <div class="detail-section">
                    <h2>📊 总提交数对比</h2>
                    <div class="chart-container">
                        <canvas id="compareChart"></canvas>
                    </div>
                </div>
            </div>
        </div>

        <div id="fallback-content" style="display: none;">
            <div class="fallback-warning">
                <strong>⚠️ 警告:</strong> Chart.js 库加载失败（可能是离线环境）。以下是数据表格形式的报告。
            </div>
        </div>

        <div class="footer">
            报告生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
        </div>
    </div>

    <script>
        function initCharts() {{
            if (typeof Chart === 'undefined') {{
                document.getElementById('chart-content').style.display = 'none';
                document.getElementById('fallback-content').style.display = 'block';
                return;
            }}

            const trendCtx = document.getElementById('trendChart').getContext('2d');
            new Chart(trendCtx, {{
                type: 'line',
                data: {{
                    labels: [{', '.join(date_labels)}],
                    datasets: [{', '.join(datasets)}]
                }},
                options: {{
                    responsive: true,
                    maintainAspectRatio: false,
                    interaction: {{
                        mode: 'index',
                        intersect: false,
                    }},
                    plugins: {{
                        tooltip: {{
                            backgroundColor: 'rgba(0, 0, 0, 0.8)',
                            padding: 12
                        }}
                    }},
                    scales: {{
                        y: {{
                            beginAtZero: true,
                            ticks: {{ stepSize: 1 }},
                            grid: {{ color: 'rgba(0, 0, 0, 0.05)' }}
                        }},
                        x: {{ grid: {{ display: false }} }}
                    }}
                }}
            }});

            const compareCtx = document.getElementById('compareChart').getContext('2d');
            new Chart(compareCtx, {{
                type: 'bar',
                data: {{
                    labels: [{', '.join([f'"{r["name"]}"' for r in repos_data])}],
                    datasets: [{', '.join(author_data)}]
                }},
                options: {{
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {{
                        legend: {{ display: false }},
                        tooltip: {{
                            backgroundColor: 'rgba(0, 0, 0, 0.8)',
                            padding: 12,
                            callbacks: {{
                                label: function(context) {{
                                    return ` 提交数: ${{context.raw}}`;
                                }}
                            }}
                        }}
                    }},
                    scales: {{
                        y: {{
                            beginAtZero: true,
                            grid: {{ color: 'rgba(0, 0, 0, 0.05)' }}
                        }},
                        x: {{ grid: {{ display: false }} }}
                    }}
                }}
            }});
        }}

        if (document.readyState === 'loading') {{
            document.addEventListener('DOMContentLoaded', initCharts);
        }} else {{
            initCharts();
        }}
    </script>
</body>
</html>
"""

    return html_content


def ensure_output_dir(output_path):
    output_dir = os.path.dirname(os.path.abspath(output_path))
    if output_dir and not os.path.exists(output_dir):
        try:
            os.makedirs(output_dir)
        except OSError as e:
            print(f"错误: 无法创建输出目录: {e}", file=sys.stderr)
            sys.exit(1)


def html_to_pdf(html_content, output_path):
    if not XHTML2PDF_AVAILABLE:
        print("错误: xhtml2pdf 库未安装。请运行: pip install xhtml2pdf", file=sys.stderr)
        print("或者使用 --format html 只生成 HTML 报告", file=sys.stderr)
        sys.exit(1)
    
    result_file = open(output_path, "w+b")
    pisa_status = pisa.CreatePDF(
        html_content,
        dest=result_file,
        encoding='utf-8'
    )
    result_file.close()
    
    if pisa_status.err:
        print(f"警告: PDF 生成可能有错误 (错误码: {pisa_status.err})", file=sys.stderr)
    
    return output_path


def save_output(html_content, output_base, output_format):
    ensure_output_dir(output_base)
    
    outputs = []
    
    if output_format in ["html", "both"]:
        html_path = f"{output_base}.html"
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(html_content)
        outputs.append(html_path)
        print(f"✅ HTML 报告已生成: {os.path.abspath(html_path)}")
    
    if output_format in ["pdf", "both"]:
        pdf_path = f"{output_base}.pdf"
        html_to_pdf(html_content, pdf_path)
        outputs.append(pdf_path)
        print(f"✅ PDF 报告已生成: {os.path.abspath(pdf_path)}")
    
    return outputs


def main():
    args = parse_args()

    all_repos = []
    if args.repo_path:
        all_repos.append(args.repo_path)
    all_repos.extend(args.repos)
    
    if not all_repos:
        print("错误: 请至少指定一个 Git 仓库路径", file=sys.stderr)
        print("用法示例:", file=sys.stderr)
        print("  单个仓库: python git_visualize.py /path/to/repo", file=sys.stderr)
        print("  多仓库对比: python git_visualize.py --repo /path1 --repo /path2", file=sys.stderr)
        sys.exit(1)
    
    is_compare_mode = len(all_repos) > 1 or args.compare
    
    since_date = validate_date(args.since, "--since")
    until_date = validate_date(args.until, "--until")

    default_since_str, default_until_str = get_default_dates()
    
    since = args.since if since_date else default_since_str
    until = args.until if until_date else default_until_str

    if since_date and until_date and since_date > until_date:
        print(f"错误: --since 日期 ({since}) 不能晚于 --until 日期 ({until})", file=sys.stderr)
        sys.exit(1)

    print(f"📊 分析模式: {'多仓库对比' if is_compare_mode else '单仓库分析'}")
    print(f"📅 统计周期: {since} 至 {until}")
    print(f"📄 输出格式: {args.format}")
    print()

    repos_data = []
    for repo_path in all_repos:
        repo_data = analyze_repo(repo_path, since, until)
        repos_data.append(repo_data)
        print(f"   - {repo_data['name']}: {repo_data['total_commits']} 次提交, {repo_data['author_count']} 位贡献者")
        print()

    if args.format in ["pdf", "both"] and not XHTML2PDF_AVAILABLE:
        print("⚠️  警告: xhtml2pdf 库未安装，无法生成 PDF")
        print("   请运行: pip install xhtml2pdf")
        print("   或者使用 --format html 只生成 HTML 报告")
        print()
        if args.format == "pdf":
            sys.exit(1)
        args.format = "html"

    print("🎨 正在生成报告...")
    
    if is_compare_mode:
        html_content = generate_compare_html(repos_data, since, until)
    else:
        html_content = generate_single_repo_html(repos_data[0], since, until)

    save_output(html_content, args.output, args.format)

    print()
    print("🎉 完成!")


if __name__ == "__main__":
    main()
