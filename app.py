import streamlit as st
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command
import uuid
# 确保导入了所有依赖项，路径正确
from graph import build_travel_graph
from state import TravelPlanState
from llm_agent import llm_parse_user_input

# --- 1. 初始化和配置 ---
st.set_page_config(page_title="✈️ 商务行程规划助手", layout="wide")


@st.cache_resource
def get_graph():
    checkpointer = MemorySaver()
    return build_travel_graph().compile(checkpointer=checkpointer)


app = get_graph()
CONFIG = {}


# --- 2. 状态管理和流程驱动函数 ---

def initialize_session():
    """初始化 Streamlit session_state。"""
    if 'thread_id' not in st.session_state:
        st.session_state.thread_id = f"st-plan-{uuid.uuid4().hex}"
        st.session_state.config = {"configurable": {"thread_id": st.session_state.thread_id}}
    if 'messages' not in st.session_state:
        st.session_state.messages = []
    if 'state' not in st.session_state:
        st.session_state.state = None
    global CONFIG
    CONFIG = st.session_state.config


def run_workflow_step(input_data=None, resume_value=None):
    """驱动 LangGraph 运行一个步骤，直到流程结束或遇到中断。"""
    st.session_state.status = "Running..."
    st.toast("正在计算下一步骤...", icon="⏳")

    try:
        if resume_value is not None:
            # 流程中断后，使用 Command(resume=...) 传递整数索引
            result = app.invoke(Command(resume=resume_value), config=CONFIG)
        else:
            # 流程开始时，传入初始状态
            result = app.invoke(input_data, config=CONFIG)

        st.session_state.state = result
        st.session_state.status = "Paused for User Input" if "__interrupt__" in result else "Completed"
        st.rerun()

    except Exception as e:
        # 捕获并显示所有 LangGraph 运行错误
        st.error(f"LangGraph 运行错误: {e}")
        st.session_state.status = "Error"


def handle_start_planning(user_prompt):
    """处理用户点击 '开始规划' 按钮的逻辑。"""
    if not user_prompt.strip():
        st.warning("请输入规划描述！")
        return
    initialize_session()
    st.session_state.status = "Starting..."
    st.session_state.messages = []

    try:
        st.session_state.messages.append(("System", "正在解析用户输入..."))
        parsed_data = llm_parse_user_input(user_prompt)
        initial_state = TravelPlanState(user_input=user_prompt, user_data=parsed_data)
        st.session_state.messages.append(("System", "输入解析成功，开始 LangGraph 流程."))
    except Exception as e:
        st.error(f"用户输入解析失败：{e}")
        return
    run_workflow_step(input_data=initial_state)


# --- 3. UI 元素和交互处理 ---

def render_interruption_ui(interrupt_data):
    """根据中断类型渲染不同的用户交互界面"""
    payload = interrupt_data[0].value

    # 审批中断 (approval)
    if payload["type"] == "approval":
        st.subheader("✅ 交通方案推荐：请审批")
        st.info(payload["message"])

        # st.markdown(f"**LLM推荐:** **{payload.get('transport_id', 'N/A')}**")
        # st.markdown(f"**价格:** {payload.get('price', 'N/A')} 元")

        col1, col2 = st.columns(2)
        with col1:
            if st.button("批准方案 (继续)", key="approve_btn", type="primary"):
                run_workflow_step(resume_value=True)
        with col2:
            if st.button("驳回方案 (手动选择)", key="reject_btn"):
                run_workflow_step(resume_value=False)

                # 手动选择中断 (manual_select_ready / select_transport)
    # 🚨 兼容所有已知的中断名称 (图一中出现的 select_transport)
    elif payload["type"] == "manual_select_ready" or payload["type"] == "select_transport":
        st.subheader("📋 请手动选择一个交通方案")

        current_state = app.get_state(CONFIG).values
        options = current_state.get('flight_options', []) + current_state.get('train_options', [])

        valid_options = [opt for opt in options
                         if opt.get('price') is not None and isinstance(opt['price'], (int, float))]

        if not valid_options:
            st.warning("⚠️ 交通选项不足，无法继续规划。")
            return

        # 1. 必须与 nodes.py 使用完全相同的排序逻辑！
        valid_options.sort(key=lambda x: x.get('departure_time', ''))

        # 2. 构建显示列表 (优化显示格式，突出日期)
        display_options = []
        for i, opt in enumerate(valid_options):
            # 获取完整的时间字符串，例如 "2026-01-15 09:00"
            dep_full = opt.get('departure_time', 'N/A')
            arr_full = opt.get('arrival_time', 'N/A')
            price = opt.get('price', 'N/A')

            # 优化显示的字符串，让它更清晰
            # 格式示例: [1. Flight] 2026-01-15 09:00 -> 11:40 | ZH 9512 | (1090 元)
            desc = f"[{i + 1}. {opt.get('type', '交通')}] {dep_full} → {arr_full} | {opt.get('id')} | ({price} 元)"
            display_options.append(desc)



        # display_options = []
        # for i, opt in enumerate(valid_options):
        #     dep_time = opt.get('departure_time', 'N/A')
        #     arr_time = opt.get('arrival_time', 'N/A')
        #     price = opt.get('price', 'N/A')
        #     desc = f"[{i + 1}. {opt['type']}] {opt['id']} - {dep_time} → {arr_time} ({price} 元)"
        #     display_options.append(desc)



        selected_desc = st.radio(
            "选择方案：",
            options=display_options,
            index=0,
            key="manual_select_radio"
        )

        # 找到用户选择的 0-based 索引
        try:
            chosen_index = display_options.index(selected_desc)
        except ValueError:
            st.error("选择错误，请重试。")
            return

        if st.button("确认选择", key="confirm_select_btn", type="primary"):
            # 🚨 核心：将 0-based 整数索引传回 LangGraph
            run_workflow_step(resume_value={"selected_index": chosen_index})

            # 继续或停止行程优化 (continue_or_stop)
    elif payload["type"] == "continue_or_stop":
        st.subheader("🗺️ 行程优化决策")
        st.info(payload["message"])

        col1, col2 = st.columns(2)
        with col1:
            if st.button("继续 (规划调研)", key="continue_plan_btn", type="primary"):
                run_workflow_step(resume_value=True)
        with col2:
            if st.button("停止 (仅生成报告)", key="stop_plan_btn"):
                run_workflow_step(resume_value=False)

    else:
        st.error(f"发现未知中断类型: {payload['type']}")


def render_completed_report(state):
    """流程完成后，渲染最终的报告"""
    st.balloons()
    st.subheader("🎉 商务行程规划完成")
    final_report = state.get('final_itinerary_report')
    if final_report:
        st.markdown(final_report)
    else:
        st.warning("最终报告内容为空。")


def main():
    initialize_session()

    st.title("✈️ LangGraph 商务行程规划助手")
    st.caption(f"当前 Thread ID: {st.session_state.thread_id}")

    with st.sidebar:
        st.header("行程描述")
        user_prompt = st.text_area(
            "请输入您的行程信息：",
            value="规划2026-1-15上海到深圳的行程：从上海市浦东新区川沙新镇黄赵路310号出发，会议地址是深圳市南山区桃园路2号，开始时间是2026-1-15 16:00，开一小时。酒店是深圳市南山区西丽街道官龙村西82号。",
            height=200
        )
        if st.button("🚀 开始规划", type="primary"):
            handle_start_planning(user_prompt)

        st.markdown("---")
        st.write(f"当前状态: **{st.session_state.get('status', 'Ready')}**")
        st.markdown("---")

        st.header("流程日志")
        for sender, msg in st.session_state.messages:
            st.markdown(f"**[{sender}]**: {msg}")

    current_state = st.session_state.state

    if current_state is None:
        st.info("请在侧边栏输入行程信息并点击 '开始规划'。")
        return

    if "__interrupt__" in current_state:
        st.sidebar.markdown("**🔴 流程暂停，需人工干预**")
        render_interruption_ui(current_state["__interrupt__"])

    elif st.session_state.status == "Completed" or current_state.get('final_itinerary_report'):
        render_completed_report(current_state)

    elif current_state.get('error_message'):
        st.error(f"规划流程因错误终止：{current_state['error_message']}")

    elif st.session_state.status in ("Running...", "Starting..."):
        st.info("LangGraph 正在后台运行...")

    else:
        st.info("流程已启动，正在等待 LangGraph 返回下一步结果或中断。")


if __name__ == "__main__":
    main()