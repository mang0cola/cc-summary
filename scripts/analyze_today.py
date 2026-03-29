#!/usr/bin/env python3
"""
分析今天在 Claude Code 中的活动
从 ~/.claude/history.jsonl 读取数据，提供项目概览和详细活动
"""

import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from collections import defaultdict

# Claude Code 数据目录
CLAUDE_HOME = Path.home() / ".claude"
HISTORY_FILE = CLAUDE_HOME / "history.jsonl"
PROJECTS_DIR = CLAUDE_HOME / "projects"
SESSIONS_DIR = CLAUDE_HOME / "sessions"

def parse_timestamp(ts):
    """将时间戳转换为 datetime 对象，支持毫秒时间戳或 ISO 字符串"""
    if isinstance(ts, (int, float)):
        # 毫秒时间戳
        return datetime.fromtimestamp(ts / 1000)
    elif isinstance(ts, str):
        # ISO 格式字符串，如 "2026-03-29T07:26:13.157Z"
        try:
            # 移除可能的时区 Z，转换为 naive UTC，然后转换为本地时间
            if ts.endswith('Z'):
                ts = ts[:-1] + '+00:00'
            dt = datetime.fromisoformat(ts)
            # 如果时区信息存在，转换为本地时间并移除时区信息以便比较
            if dt.tzinfo is not None:
                dt = dt.astimezone().replace(tzinfo=None)
            return dt
        except ValueError:
            # 尝试其他格式
            pass
    # 如果无法解析，返回当前时间
    return datetime.now()

def is_today(dt):
    """检查日期时间是否是今天"""
    today = datetime.now().date()
    return dt.date() == today

def encode_project_path(project_path):
    """将项目路径编码为目录名称格式"""
    if not project_path:
        return None
    # 替换路径分隔符为连字符（保留开头的斜杠转换为连字符）
    encoded = project_path.replace('/', '-')
    return encoded

def decode_project_dir(project_dir):
    """将目录名称解码回项目路径"""
    if not project_dir:
        return None
    # 添加开头的斜杠，替换连字符为路径分隔符
    decoded = '/' + project_dir.replace('-', '/')
    return decoded

def get_today_activities():
    """获取今天的活动记录"""
    activities = []

    if not HISTORY_FILE.exists():
        print(f"错误: 历史文件不存在: {HISTORY_FILE}", file=sys.stderr)
        return activities

    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    today_end = today_start + timedelta(days=1)

    try:
        with open(HISTORY_FILE, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue

                try:
                    record = json.loads(line)
                    timestamp = record.get('timestamp')
                    if not timestamp:
                        continue

                    dt = parse_timestamp(timestamp)
                    if today_start <= dt < today_end:
                        activities.append({
                            'timestamp': timestamp,
                            'datetime': dt,
                            'display': record.get('display', ''),
                            'project': record.get('project'),
                            'sessionId': record.get('sessionId'),
                            'raw': record
                        })
                except json.JSONDecodeError as e:
                    print(f"警告: 行 {line_num} JSON 解析错误: {e}", file=sys.stderr)
                    continue
    except Exception as e:
        print(f"错误: 读取历史文件失败: {e}", file=sys.stderr)

    return activities

def analyze_projects(activities):
    """分析项目活动统计"""
    project_stats = defaultdict(lambda: {
        'count': 0,
        'last_activity': None,
        'activities': [],
        'display_names': set()
    })

    for activity in activities:
        project_path = activity['project']
        if not project_path:
            continue

        # 提取项目名称（路径的最后一部分）
        project_name = os.path.basename(project_path.rstrip('/')) or project_path

        stats = project_stats[project_path]
        stats['count'] += 1
        stats['activities'].append(activity)

        # 更新最后活动时间
        if not stats['last_activity'] or activity['datetime'] > stats['last_activity']:
            stats['last_activity'] = activity['datetime']

        # 收集显示名称变体
        if activity['display']:
            stats['display_names'].add(activity['display'][:50])  # 只取前50字符

    # 转换为排序列表
    project_list = []
    for project_path, stats in project_stats.items():
        project_name = os.path.basename(project_path.rstrip('/')) or project_path
        project_list.append({
            'path': project_path,
            'name': project_name,
            'count': stats['count'],
            'last_activity': stats['last_activity'],
            'activities': stats['activities'],
            'display_preview': list(stats['display_names'])[:3] if stats['display_names'] else []
        })

    # 按活动次数降序排序
    project_list.sort(key=lambda x: x['count'], reverse=True)

    return project_list

def get_project_details(project_path):
    """获取项目的详细活动信息"""
    encoded_name = encode_project_path(project_path)
    if not encoded_name:
        return None

    project_dir = PROJECTS_DIR / encoded_name
    if not project_dir.exists() or not project_dir.is_dir():
        return None

    # 查找项目目录中的转录文件
    transcript_files = list(project_dir.glob("*.jsonl"))
    if not transcript_files:
        return None

    # 获取今天的会话
    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    today_end = today_start + timedelta(days=1)

    project_activities = []

    for transcript_file in transcript_files:
        try:
            with open(transcript_file, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue

                    try:
                        record = json.loads(line)
                        timestamp = record.get('timestamp')
                        if not timestamp:
                            continue

                        dt = parse_timestamp(timestamp)
                        if today_start <= dt < today_end:
                            # 提取有用的信息
                            activity_type = record.get('type', '')
                            message = record.get('message', {})
                            content = message.get('content', '') if isinstance(message, dict) else ''

                            # 简化内容显示
                            display_content = ''
                            if isinstance(content, str):
                                display_content = content[:100] + '...' if len(content) > 100 else content
                            elif isinstance(content, list):
                                # 处理多部分内容
                                text_parts = []
                                for part in content:
                                    if isinstance(part, dict) and part.get('type') == 'text':
                                        text_parts.append(part.get('text', ''))
                                display_content = ' '.join(text_parts)[:100] + '...' if text_parts else '[复杂内容]'

                            project_activities.append({
                                'timestamp': timestamp,
                                'datetime': dt,
                                'type': activity_type,
                                'content': display_content,
                                'raw': record
                            })
                    except json.JSONDecodeError:
                        continue
        except Exception as e:
            print(f"警告: 读取转录文件 {transcript_file} 失败: {e}", file=sys.stderr)
            continue

    # 按时间排序
    project_activities.sort(key=lambda x: x['datetime'])

    return {
        'path': project_path,
        'encoded_name': encoded_name,
        'project_dir': str(project_dir),
        'activities': project_activities,
        'activity_count': len(project_activities)
    }

def format_time(dt):
    """格式化时间显示"""
    return dt.strftime("%H:%M")

def format_duration(start, end):
    """格式化持续时间"""
    duration = end - start
    hours = duration.seconds // 3600
    minutes = (duration.seconds % 3600) // 60
    if hours > 0:
        return f"{hours}小时{minutes}分钟"
    elif minutes > 0:
        return f"{minutes}分钟"
    else:
        return f"{duration.seconds}秒"

def generate_summary_report(activities, project_list):
    """生成总结报告"""
    if not activities:
        return "今天在 Claude Code 中暂无活动记录。"

    today_str = datetime.now().strftime("%Y-%m-%d")
    total_activities = len(activities)
    project_count = len(project_list)

    report_lines = []
    report_lines.append(f"# 今日 Claude Code 活动总结")
    report_lines.append(f"**日期**: {today_str}")
    report_lines.append(f"**总活动数**: {total_activities}")
    report_lines.append(f"**涉及项目**: {project_count}")
    report_lines.append("")

    if project_list:
        report_lines.append("## 项目概览")
        for i, project in enumerate(project_list, 1):
            last_time = format_time(project['last_activity']) if project['last_activity'] else "未知"
            preview = ""
            if project['display_preview']:
                preview_items = [f'"{p}..."' for p in project['display_preview'][:2]]
                preview = f" | 示例: {', '.join(preview_items)}"

            report_lines.append(f"{i}. **{project['name']}** ({project['count']}次活动)")
            report_lines.append(f"   - 最后活动: {last_time}")
            report_lines.append(f"   - 路径: {project['path']}")
            if preview:
                report_lines.append(f"   - {preview}")
            report_lines.append("")

    # 显示最近活动
    recent_activities = sorted(activities, key=lambda x: x['datetime'], reverse=True)[:10]
    if recent_activities:
        report_lines.append("## 最近活动")
        for activity in recent_activities:
            time_str = format_time(activity['datetime'])
            project_name = os.path.basename(activity['project'].rstrip('/')) if activity['project'] else "未知项目"
            display = activity['display'][:50] + '...' if len(activity['display']) > 50 else activity['display']
            report_lines.append(f"- **{time_str}** - {project_name}: {display}")

    return "\n".join(report_lines)

def generate_project_report(project_details):
    """生成项目详细报告"""
    if not project_details or not project_details['activities']:
        return f"项目 '{project_details['path']}' 今天没有活动记录。"

    project_path = project_details['path']
    activity_count = project_details['activity_count']
    activities = project_details['activities']

    # 计算时间范围
    if activities:
        start_time = activities[0]['datetime']
        end_time = activities[-1]['datetime']
        time_range = f"{format_time(start_time)} - {format_time(end_time)}"
        duration = format_duration(start_time, end_time)
    else:
        time_range = "未知"
        duration = "未知"

    report_lines = []
    report_lines.append(f"# 项目详情: {os.path.basename(project_path.rstrip('/'))}")
    report_lines.append(f"**路径**: {project_path}")
    report_lines.append(f"**今日活动数**: {activity_count}")
    report_lines.append(f"**活动时间范围**: {time_range} (持续: {duration})")
    report_lines.append("")

    report_lines.append("## 活动时间线")
    for i, activity in enumerate(activities, 1):
        time_str = format_time(activity['datetime'])
        activity_type = activity['type']
        content = activity['content']

        # 根据类型格式化显示
        if activity_type == 'user':
            report_lines.append(f"{i}. **{time_str}** - 用户输入: {content}")
        elif activity_type == 'assistant':
            report_lines.append(f"{i}. **{time_str}** - Claude 响应: {content}")
        elif 'tool' in activity_type.lower():
            report_lines.append(f"{i}. **{time_str}** - 工具调用: {content}")
        else:
            report_lines.append(f"{i}. **{time_str}** - {activity_type}: {content}")

    return "\n".join(report_lines)

def main():
    """主函数"""
    print("正在分析今天在 Claude Code 中的活动...", file=sys.stderr)

    # 检查数据目录
    if not CLAUDE_HOME.exists():
        print(f"错误: Claude Code 数据目录不存在: {CLAUDE_HOME}", file=sys.stderr)
        return 1

    # 获取今日活动
    activities = get_today_activities()

    if not activities:
        print("今天在 Claude Code 中暂无活动记录。")
        return 0

    # 分析项目
    project_list = analyze_projects(activities)

    # 生成报告
    report = generate_summary_report(activities, project_list)
    print(report)

    # 如果指定了项目参数，显示项目详情
    if len(sys.argv) > 1:
        project_arg = sys.argv[1]
        # 尝试匹配项目
        matched_project = None
        for project in project_list:
            if project_arg in project['name'] or project_arg in project['path']:
                matched_project = project
                break

        if matched_project:
            print("\n" + "="*60 + "\n", file=sys.stderr)
            print(f"正在获取项目详情: {matched_project['name']}", file=sys.stderr)

            project_details = get_project_details(matched_project['path'])
            if project_details:
                project_report = generate_project_report(project_details)
                print(project_report)
            else:
                print(f"无法获取项目 '{matched_project['name']}' 的详细信息。")
        else:
            print(f"未找到匹配的项目: {project_arg}")

    return 0

if __name__ == "__main__":
    sys.exit(main())