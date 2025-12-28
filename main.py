# # main.py (最终修正版本)
# from langgraph.checkpoint.memory import MemorySaver
# from langgraph.errors import GraphInterrupt
# import uuid
# from graph import build_travel_graph
# from llm_agent import llm_parse_user_input
# from state import TravelPlanState
# from datetime import datetime, timedelta
# from pprint import pprint
# from langgraph.types import Command, interrupt
#
# # --------------------------------------------------
# # 1. 模拟用户输入和初始数据
# # --------------------------------------------------
# USER_PROMPT = "规划2026-1-15上海到深圳的行程：从上海市浦东新区川沙新镇黄赵路310号出发，会议地址是深圳市南山区桃园路2号，开始时间是2026-1-15 16:00，开一小时。酒店是深圳市南山区西丽街道官龙村西82号。"
#
# def run_planner():
#     # 编译图结构
#     checkpointer = MemorySaver()
#     app = build_travel_graph().compile(checkpointer=checkpointer)
#     initial_parsed_data = llm_parse_user_input(USER_PROMPT)
#
#     print("--- ✈️ 行程规划助手启动 ---")
#     print(
#         f"初始输入: {initial_parsed_data['origin_city']} -> {initial_parsed_data['destination_city']} ({initial_parsed_data['departure_date']})")
#
#     initial_state = TravelPlanState(
#         user_input=USER_PROMPT,
#         approved=None  # 确保人工审批状态正确初始化
#     )
#
#     # 3. 运行图
#     final_state = None
#     thread_id = f"test-plan-{uuid.uuid4().hex}"
#     config = {
#         "configurable": {"thread_id": thread_id},
#         "recursion_limit": 10
#     }
#     print(f"使用的 LangGraph thread_id: {thread_id}")
#
#     state = app.invoke(initial_state, config=config)
#
#     while "__interrupt__" in state:
#         print(state["__interrupt__"])
#         payload = state["__interrupt__"][0].value
#
#         print("\n⚠️ 流程暂停")
#
#         resume_value = None
#
#         if payload["type"] == "approval":
#             print(payload["message"])
#             while True:
#                 x = input("是否同意？(Y/N): ").lower()
#                 if x in ("y", "yes"):
#                     resume_value = True
#                     break
#                 elif x in ("n", "no"):
#                     resume_value = False
#                     break
#
#         elif payload["type"] == "select_transport":
#             options = payload["options"]
#             print("\n📋 可选交通方案如下：\n")
#
#             for i, opt in enumerate(options, 1):
#                 dep_dt = f"{opt.get('departure_date')} {opt.get('departure_time')}"
#                 arr_dt = f"{opt.get('arrival_date')} {opt.get('arrival_time')}"
#                 price = opt.get("price", "N/A")
#                 arrival_hub = opt.get("arrival_hub", "未知")
#                 transport_type = opt.get("type", "交通")
#                 transport_id = opt.get("id", "")
#
#                 print(
#                     f"{i}. {transport_type} {transport_id} ({opt.get('departure_hub')} → {arrival_hub})\n"
#                     f"   ⏰ 时间: {dep_dt} → {arr_dt}\n"
#                     f"   📍 到达枢纽: {arrival_hub}\n"
#                     f"   💰 价格: {price} 元\n"
#                 )
#
#             while True:
#                 try:
#                     user_input_number = int(input("请选择第几个方案: "))
#
#                     # 🚨 核心修复：将 1-based 序号转换为 0-based 索引
#                     resume_value = user_input_number - 1
#
#                     # 简单的校验
#                     if 0 <= resume_value < len(options):
#                         break
#                     else:
#                         print(f"输入序号 {user_input_number} 超出范围。")
#                 except ValueError:
#                     print("请输入整数")
#
#         elif payload["type"] == "continue_or_stop":
#             print(payload["message"])
#             while True:
#                 x = input("继续？(Y/N): ").lower()
#                 if x in ("y", "yes"):
#                     resume_value = True
#                     break
#                 elif x in ("n", "no"):
#                     resume_value = False
#                     break
#
#         else:
#             raise RuntimeError(f"未知 interrupt 类型: {payload['type']}")
#
#         state = app.invoke(
#             Command(resume=resume_value),
#             config=config
#         )
#
#     final_state = state
#
#     if final_state is None:
#         print("❌ 流程未能完成。")
#         return
#
#
#     print("\n--- 🏁 运行总结 ---")
#
#     # 检查流程是否因错误终止
#     if final_state.get('error_message'):
#         print(f"❌ 流程在中间步骤终止。错误信息: {final_state['error_message']}")
#     else:
#         print("✅ 前期规划运行成功。数据状态如下：")
#
#     # --- 打印中间结果摘要 ---
#     selected = final_state.get('selected_transport')
#     # 确保 meeting_start_dt 从 final_state 中获取
#     meeting_start_dt = final_state.get('user_data', {}).get('meeting_start_dt')
#     actual_arrival = final_state.get('user_data', {}).get('actual_arrival_at_venue')
#
#     print("\n**【节点 1, 2, 3 结果】**")
#     print(f"   - 会议开始时间: {meeting_start_dt.strftime('%Y-%m-%d %H:%M') if meeting_start_dt else 'N/A'}")
#     # ... (其他打印逻辑保持不变)
#
#     print("-" * 30)
#
#     print("   - 选定班次: ")
#     if selected:
#         commute_info = selected.get('details', {})
#         buffer_minutes = 90
#         # 修正：selected 中的时间现在是 datetime 对象
#         departure_dt = selected['start_time']
#         actual_start_time = departure_dt - timedelta(minutes=buffer_minutes)
#
#         print(f"       > 类型/ID: {selected['description']}")
#         print(
#             f"       > 班次时间: {departure_dt.strftime('%H:%M')} (起飞/发车) -> {selected['end_time'].strftime('%H:%M')} (到达)")
#         print(f"       > 价格: {commute_info.get('price', 'N/A')} 元")
#         print(f"       > 需在 {actual_start_time.strftime('%H:%M')} 从家出发 (含缓冲)。")
#         print(
#             f"       > 预估到达会议地时间: {actual_arrival.strftime('%H:%M') if actual_arrival else 'N/A'} (远早于会议开始时间)。")
#         print(f"       > 到达枢纽: {selected['location']['name']}")
#
#     else:
#         print("   - 选定班次: 无 (流程在节点 3a 之后结束，或 3b 失败)")
#
#     # --- 打印最终报告内容和完整状态 (逻辑不变) ---
#     final_report = final_state.get('final_itinerary_report')
#
#     if final_report and len(final_report.strip()) > 0:
#         print("\n\n*** ✅ 最终商务行程报告 (Markdown) ***")
#         print("=" * 60)
#         print(final_report)
#         print("=" * 60)
#     else:
#         print("\n\n*** ⚠️ 最终报告生成失败或为空 ***")
#         print(f"状态中的 final_itinerary_report 长度: {len(final_report or '')}")
#
#     print("\n\n*** 🔍 完整的 TravelPlanState 状态内容 (摘要) ***")
#
#     summary_state = final_state.copy()
#     # ... (摘要逻辑不变) ...
#     report_len = len(final_state.get('final_itinerary_report', ''))
#     summary_state['final_itinerary_report'] = f"<{report_len} 字符的最终报告>"
#
#     # 打印摘要中的关键时间
#     summary_state['user_data']['meeting_start_dt'] = summary_state['user_data']['meeting_start_dt'].strftime(
#         '%Y-%m-%d %H:%M')
#     summary_state['user_data']['actual_arrival_at_venue'] = summary_state['user_data'][
#         'actual_arrival_at_venue'].strftime('%Y-%m-%d %H:%M') if summary_state['user_data'].get(
#         'actual_arrival_at_venue') else None
#
#     # 删除长字段以简化 pprint
#     del summary_state['user_input']
#     del summary_state['flight_options']
#     del summary_state['train_options']
#
#     pprint(summary_state, indent=2)
#
#
# if __name__ == "__main__":
#     run_planner()