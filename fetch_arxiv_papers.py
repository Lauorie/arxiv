#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import json
import requests
import xml.etree.ElementTree as ET
import time
from typing import Dict, List, Optional
import os
from datetime import datetime

def fetch_arxiv_paper_info(arxiv_id: str) -> Optional[Dict[str, str]]:
    """
    从arxiv API获取论文信息

    Args:
        arxiv_id: arxiv论文ID（例如: 2401.12345 或 2401.12345v2）

    Returns:
        包含标题、摘要、作者、发表时间、arXiv ID、PDF链接的字典；失败返回None
    """
    # 清理arxiv_id，移除版本号（API会自动返回最新版本）
    clean_id = arxiv_id.split('v')[0]

    # 构造arxiv API URL
    api_url = f"http://export.arxiv.org/api/query?id_list={clean_id}"

    try:
        # 发送请求
        response = requests.get(api_url, timeout=30)
        response.raise_for_status()

        # 解析XML响应
        root = ET.fromstring(response.content)

        # 定义命名空间
        namespaces = {
            'atom': 'http://www.w3.org/2005/Atom',
            'arxiv': 'http://arxiv.org/schemas/atom'
        }

        # 查找第一个entry元素
        entry = root.find('atom:entry', namespaces)
        if entry is None:
            print(f"未找到论文信息: {arxiv_id}")
            return None

        # 提取标题
        title_elem = entry.find('atom:title', namespaces)
        title = title_elem.text.strip().replace('\n', ' ').replace('  ', ' ') if title_elem is not None else ""

        # 提取摘要
        summary_elem = entry.find('atom:summary', namespaces)
        abstract = summary_elem.text.strip().replace('\n', ' ').replace('  ', ' ') if summary_elem is not None else ""

        # 提取作者列表
        author_elems = entry.findall('atom:author', namespaces)
        authors = []
        for author_elem in author_elems:
            name_elem = author_elem.find('atom:name', namespaces)
            if name_elem is not None and name_elem.text:
                authors.append(name_elem.text.strip())
        authors_str = ', '.join(authors)

        # 提取发表时间（published）
        published_elem = entry.find('atom:published', namespaces)
        published_str = ""
        if published_elem is not None and published_elem.text:
            # 解析ISO时间字符串
            try:
                dt = datetime.fromisoformat(published_elem.text.replace('Z', '+00:00'))
                published_str = dt.strftime('%Y-%m-%d %H:%M:%S UTC')
            except Exception as e:
                print(f"时间解析失败 {arxiv_id}: {e}")
                published_str = published_elem.text.strip()

        # 提取PDF链接（通常为 <arxiv:pdf> 或通过ID构造）
        pdf_url = ""
        pdf_link_elem = entry.find('arxiv:pdf', namespaces)
        if pdf_link_elem is not None and 'href' in pdf_link_elem.attrib:
            pdf_url = pdf_link_elem.attrib['href']
            if not pdf_url.startswith('http'):
                pdf_url = 'https://arxiv.org' + pdf_url
        else:
            # 备用：构造标准PDF链接
            pdf_url = f"https://arxiv.org/pdf/{clean_id}"

        # 返回完整信息
        return {
            'title': title,
            'abstract': abstract,
            'authors': authors_str,
            'published': published_str,
            'arxiv_id': arxiv_id,
            'pdf_url': pdf_url,
        }

    except requests.RequestException as e:
        print(f"请求错误 {arxiv_id}: {e}")
        return None
    except ET.ParseError as e:
        print(f"XML解析错误 {arxiv_id}: {e}")
        return None
    except Exception as e:
        print(f"获取论文信息时出错 {arxiv_id}: {e}")
        return None

def process_json_file(input_file: str, output_file: str, checkpoint_file: str = None):
    """
    处理JSON文件，获取arxiv论文信息并保存结果
    
    Args:
        input_file: 输入JSON文件路径
        output_file: 输出JSON文件路径
        checkpoint_file: 检查点文件路径，用于恢复中断的处理
    """
    print(f"正在读取文件: {input_file}")
    
    # 读取原始JSON文件
    try:
        with open(input_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except Exception as e:
        print(f"读取文件失败: {e}")
        return
    
    print(f"找到 {len(data)} 个条目")
    
    # 检查是否有检查点文件
    start_index = 0
    processed_data = []
    if checkpoint_file and os.path.exists(checkpoint_file):
        try:
            with open(checkpoint_file, 'r', encoding='utf-8') as f:
                checkpoint = json.load(f)
                start_index = checkpoint.get('last_processed_index', 0) + 1
                processed_data = checkpoint.get('processed_data', [])
            print(f"从检查点恢复，开始处理第 {start_index + 1} 个条目")
        except Exception as e:
            print(f"读取检查点失败，从头开始: {e}")
            start_index = 0
            processed_data = []
    
    # 处理统计信息
    total_papers = 0
    successful_fetches = 0
    
    # 处理每个条目
    for i in range(start_index, len(data)):
        item = data[i]
        current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{current_time}] 处理条目 {i+1}/{len(data)}: {item.get('qid', 'unknown')}")
        
        # 复制原始数据
        new_item = item.copy()
        
        # 获取arxiv ID列表
        arxiv_ids = item.get('answer_arxiv_id', [])
        if not arxiv_ids:
            print(f"  跳过: 没有arxiv ID")
            processed_data.append(new_item)
            continue
        
        # 为每个arxiv ID获取论文信息
        papers_info = []
        for j, arxiv_id in enumerate(arxiv_ids):
            total_papers += 1
            print(f"  获取论文信息 ({j+1}/{len(arxiv_ids)}): {arxiv_id}")
            
            paper_info = fetch_arxiv_paper_info(arxiv_id)
            if paper_info:
                papers_info.append(paper_info)
                successful_fetches += 1
                print(f"    成功: {paper_info['title'][:100]}...")
            else:
                print(f"    失败: 无法获取信息")
            
            # 添加延迟以避免过度请求
            time.sleep(0.5)
        
        # 添加论文信息到新条目
        new_item['papers_info'] = papers_info
        processed_data.append(new_item)
        
        # 每处理10个条目保存一次检查点
        if (i + 1) % 10 == 0 and checkpoint_file:
            try:
                checkpoint_data = {
                    'last_processed_index': i,
                    'processed_data': processed_data,
                    'timestamp': datetime.now().isoformat(),
                    'total_papers': total_papers,
                    'successful_fetches': successful_fetches
                }
                with open(checkpoint_file, 'w', encoding='utf-8') as f:
                    json.dump(checkpoint_data, f, ensure_ascii=False, indent=2)
                print(f"  保存检查点: 已处理 {i+1} 个条目")
            except Exception as e:
                print(f"  保存检查点失败: {e}")
        
        # 每处理50个条目输出进度统计
        if (i + 1) % 50 == 0:
            success_rate = (successful_fetches / total_papers * 100) if total_papers > 0 else 0
            print(f"  进度统计: 已处理 {i+1}/{len(data)} 条目，成功率: {success_rate:.1f}%")
    
    # 保存最终结果
    print(f"\n正在保存最终结果到: {output_file}")
    try:
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(processed_data, f, ensure_ascii=False, indent=2)
        print(f"保存成功!")
        print(f"\n最终统计信息:")
        print(f"  处理条目数: {len(processed_data)}")
        print(f"  总论文数: {total_papers}")
        print(f"  成功获取: {successful_fetches}")
        print(f"  失败数量: {total_papers - successful_fetches}")
        success_rate = (successful_fetches / total_papers * 100) if total_papers > 0 else 0
        print(f"  成功率: {success_rate:.1f}%")
        
        # 删除检查点文件
        if checkpoint_file and os.path.exists(checkpoint_file):
            os.remove(checkpoint_file)
            print(f"删除检查点文件: {checkpoint_file}")
            
    except Exception as e:
        print(f"保存文件失败: {e}")

def main():
    input_file = "/root/app/Compare-papers/pasa-data/RealScholarQuery.json"
    output_file = "/root/app/Compare-papers/pasa-data/RealScholarQuery_arxiv.json"
    checkpoint_file = "/root/app/Compare-papers/pasa-data/RealScholarQuery_checkpoint.json"
    
    if not os.path.exists(input_file):
        print(f"输入文件不存在: {input_file}")
        return
    
    print("开始处理arxiv论文信息...")
    print("如果需要中断处理，可以按 Ctrl+C，程序会保存检查点以便恢复")
    
    try:
        process_json_file(input_file, output_file, checkpoint_file)
        print("处理完成!")
    except KeyboardInterrupt:
        print("\n用户中断处理，检查点已保存")
        print("重新运行脚本可以从上次中断的地方继续")
    except Exception as e:
        print(f"处理过程中出错: {e}")

if __name__ == "__main__":
    main() 
