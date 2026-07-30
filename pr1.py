import abc
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import psutil
import streamlit as st

# Set up page configuration for a wide, professional layout
st.set_page_config(page_title="MEC Offloading Framework", layout="wide")


# =====================================================================
# LAYER 1: INTERFACE FOR REPLACEABLE ENVIRONMENTS
# =====================================================================
class BaseEnvironment(abc.ABC):

    @abc.abstractmethod
    def has_tasks(self) -> bool:
        pass

    @abc.abstractmethod
    def get_next_task(self) -> dict:
        pass

    @abc.abstractmethod
    def get_network_bandwidth(self, node_name: str) -> float:
        pass


# =====================================================================
# LAYER 2: ENVIRONMENT PLUGINS (Synthetic, Manual, and File Upload)
# =====================================================================
class SyntheticRandomEnvironment(BaseEnvironment):

    def __init__(self, total_tasks=20):
        self.total_tasks = total_tasks
        self.current_task_idx = 0

    def has_tasks(self):
        return self.current_task_idx < self.total_tasks

    def get_next_task(self):
        self.current_task_idx += 1
        return {
            "id": self.current_task_idx,
            "data_size": np.random.uniform(100, 600),
            "cpu_cycles": np.random.uniform(15000, 50000),
            "deadline": np.random.uniform(0.3, 1.0),
            "security_req": np.random.randint(1, 4),
        }

    def get_network_bandwidth(self, node_name):
        return (
            np.random.uniform(5000, 15000)
            if node_name == "Edge"
            else np.random.uniform(4000, 12000)
        )


class ManualInputEnvironment(BaseEnvironment):

    def __init__(self, task_dict):
        self.task = task_dict
        self.executed = False

    def has_tasks(self):
        return not self.executed

    def get_next_task(self):
        self.executed = True
        return self.task

    def get_network_bandwidth(self, node_name):
        return 9500.0 if node_name == "Edge" else 7500.0


class CSVUploadEnvironment(BaseEnvironment):

    def __init__(self, dataframe):
        self.df = dataframe
        self.current_row = 0
        self.total_tasks = len(dataframe)

    def has_tasks(self):
        return self.current_row < self.total_tasks

    def get_next_task(self):
        row = self.df.iloc[self.current_row]
        self.current_row += 1
        return {
            "id": int(row.get("Task_ID", self.current_row)),
            "data_size": float(row.get("Data_Size_KB", 400)),
            "cpu_cycles": float(row.get("CPU_Cycles", 40000)),
            "deadline": float(row.get("Deadline_Sec", 0.3)),
            "security_req": int(row.get("Security_Requirement", 3)),
        }

    def get_network_bandwidth(self, node_name):
        return np.random.uniform(6000, 14000)


# =====================================================================
# HARDWARE TELEMETRY MODULE
# =====================================================================
class HardwareTelemetryModule:

    @staticmethod
    def get_system_hardware_profile():
        cpu_count_logical = psutil.cpu_count(logical=True) or 1
        cpu_count_physical = psutil.cpu_count(logical=False) or cpu_count_logical

        cpu_freq = psutil.cpu_freq()
        current_freq_ghz = (
            cpu_freq.current / 1000.0 if cpu_freq and cpu_freq.current else 2.5
        )

        cpu_percent = psutil.cpu_percent(interval=0.1)
        ram = psutil.virtual_memory()

        return {
            "cpu_cores_physical": cpu_count_physical,
            "cpu_cores_logical": cpu_count_logical,
            "cpu_freq_ghz": current_freq_ghz,
            "cpu_load_pct": cpu_percent,
            "ram_total_gb": round(ram.total / (1024**3), 2),
            "ram_available_gb": round(ram.available / (1024**3), 2),
        }

    @staticmethod
    def compute_local_compute_power(hw_profile):
        if hw_profile is None:
            return 1.0

        # Scale raw host specs down to simulate a constrained mobile device
        base_capacity = (
            hw_profile["cpu_freq_ghz"] * hw_profile["cpu_cores_physical"]
        ) / 6.0
        available_headroom = (100 - hw_profile["cpu_load_pct"]) / 100.0

        effective_speed = max(0.8, base_capacity * available_headroom)
        return min(effective_speed, 1.8)  # Cap mobile speed below Edge (4.0)


# =====================================================================
# LAYER 3: CORE OPTIMIZATION & HEURISTIC ENGINE
# =====================================================================
class TaskOffloadingFrameworkEngine:

    def __init__(
        self,
        environment_plugin: BaseEnvironment,
        initial_battery: float,
        hw_profile=None,
    ):
        self.env = environment_plugin
        self.battery = initial_battery
        local_speed = HardwareTelemetryModule.compute_local_compute_power(hw_profile)
        local_load = hw_profile["cpu_load_pct"] if hw_profile else 20
        self.nodes = {
            "Local": {
                "speed": local_speed,
                "energy_factor": 0.8,
                "security": 5,
                "task_received": 0,
                "task_completed": 0,
                "current_load": local_load,
            },
            "Edge": {
                "speed": 4.0,
                "energy_factor": 0.05,
                "security": 4,
                "task_received": 0,
                "task_completed": 0,
                "current_load": 30,
            },
            "Cloud": {
                "speed": 8.0,
                "energy_factor": 0.02,
                "security": 3,
                "task_received": 0,
                "task_completed": 0,
                "current_load": 40,
            },
        }

    def get_reliability(self, node_name):
        node = self.nodes[node_name]
        if node["task_received"] == 0:
            return 1.0

        return node["task_completed"] / node["task_received"]

    def calculate_heuristic_weights(self):
        if self.battery < 20:
            return np.array([0.1, 0.5, 0.2, 0.1, 0.1])  # Heavy energy focus
        elif self.battery < 50:
            return np.array([0.2, 0.3, 0.2, 0.1, 0.2])
        return np.array([0.25, 0.2, 0.2, 0.15, 0.2])  # Balanced state

    def evaluate(self):
        history = {
            "task_id": [],
            "battery": [],
            "weights": [],
            "decisions": [],
            "latency": [],
            "energy": [],
            "scores": [],
            "req_security": [],
            "deadlines": [],
            "drop_reason": [],
            "base_local_lat": [],
            "base_local_eng": [],
        }
        (
            base_local_lat,
            base_local_eng,
            fw_total_lat,
            fw_total_eng,
            failed_tasks,
        ) = (0, 0, 0, 0, 0)

        while self.env.has_tasks():
            task = self.env.get_next_task()
            weights = self.calculate_heuristic_weights()

            t_loc_lat = task["cpu_cycles"] / (self.nodes["Local"]["speed"] * 100000)
            t_loc_eng = t_loc_lat * self.nodes["Local"]["energy_factor"]

            raw_matrix = np.zeros((3, 5))
            node_names = ["Local", "Edge", "Cloud"]

            for r_idx, name in enumerate(node_names):
                node = self.nodes[name]

                if name == "Local":
                    lat = t_loc_lat
                    eng = t_loc_eng
                else:
                    bw = self.env.get_network_bandwidth(name)
                    trans_time = task["data_size"] / bw

                    effective_speed = node["speed"] * (1 - node["current_load"] / 100)
                    effective_speed = max(0.5, effective_speed)

                    proc_time = task["cpu_cycles"] / (effective_speed * 100000)
                    lat = trans_time + proc_time

                    proc_energy = proc_time * node["energy_factor"]
                    trans_energy = trans_time * 0.3
                    eng = proc_energy + trans_energy

                raw_matrix[r_idx, 0] = lat
                raw_matrix[r_idx, 1] = eng
                raw_matrix[r_idx, 2] = node["security"]
                raw_matrix[r_idx, 3] = self.get_reliability(name)
                raw_matrix[r_idx, 4] = lat / task["deadline"]

            # Threshold Filters
            valid_rows = [True, True, True]
            sec_failed_nodes = []
            lat_failed_nodes = []

            for r_idx, name in enumerate(node_names):
                sec_fail = raw_matrix[r_idx, 2] < task["security_req"]
                lat_fail = raw_matrix[r_idx, 0] > task["deadline"]

                if sec_fail:
                    sec_failed_nodes.append(name)
                if lat_fail:
                    lat_failed_nodes.append(name)

                if sec_fail or lat_fail:
                    valid_rows[r_idx] = False

            if not any(valid_rows):
                failed_tasks += 1
                self.battery = max(0.0, self.battery - 0.5)

                # Determine explicit drop reason
                reasons = []
                if len(sec_failed_nodes) == 3:
                    reasons.append(
                        f"Security Requirement ({task['security_req']}/5) exceeded all available nodes."
                    )
                elif len(sec_failed_nodes) > 0:
                    reasons.append(
                        f"Security Requirement ({task['security_req']}/5) rejected nodes: {', '.join(sec_failed_nodes)}."
                    )

                if len(lat_failed_nodes) == 3:
                    reasons.append(
                        f"Deadline constraint ({task['deadline']:.2f}s) was violated across all nodes."
                    )
                elif len(lat_failed_nodes) > 0:
                    reasons.append(
                        f"Execution latency exceeded deadline ({task['deadline']:.2f}s) on nodes: {', '.join(lat_failed_nodes)}."
                    )

                drop_reason_str = (
                    " | ".join(reasons)
                    if reasons
                    else "Violated multi-constraint performance thresholds."
                )

                history["task_id"].append(task["id"])
                history["battery"].append(self.battery)
                history["weights"].append(weights)
                history["decisions"].append("Dropped")
                history["latency"].append(0)
                history["energy"].append(0)
                history["scores"].append(1.0)
                history["req_security"].append(task["security_req"])
                history["deadlines"].append(task["deadline"])
                history["drop_reason"].append(drop_reason_str)
                history["base_local_lat"].append(t_loc_lat)
                history["base_local_eng"].append(t_loc_eng)
                history.setdefault("reliability", []).append(0.0)
                continue

            # Accumulate baseline metrics for all evaluated tasks
            base_local_lat += t_loc_lat
            base_local_eng += t_loc_eng
            history["base_local_lat"].append(t_loc_lat)
            history["base_local_eng"].append(t_loc_eng)

            # Normalization Matrix (0=Best, 1=Worst)
            norm_matrix = np.zeros((3, 5))

            for c in [0, 1]:
                min_v, max_v = raw_matrix[:, c].min(), raw_matrix[:, c].max()
                if abs(max_v - min_v) < 1e-9:
                    norm_matrix[:, c] = 0
                else:
                    norm_matrix[:, c] = (raw_matrix[:, c] - min_v) / (max_v - min_v)

            for c in [2, 3]:
                min_v, max_v = raw_matrix[:, c].min(), raw_matrix[:, c].max()
                norm_matrix[:, c] = (max_v - raw_matrix[:, c]) / (max_v - min_v + 1e-6)

            deadline_ratio = raw_matrix[:, 4]
            norm_matrix[:, 4] = np.minimum(deadline_ratio, 2.0) / 2.0

            # Optimization Decision
            best_score, best_decision = float("inf"), -1
            for r_idx in range(3):
                if not valid_rows[r_idx]:
                    continue
                score = np.dot(norm_matrix[r_idx, :], weights)
                if score < best_score:
                    best_score = score
                    best_decision = r_idx

            chosen_node = node_names[best_decision]
            self.nodes[chosen_node]["task_received"] += 1

            actual_lat = raw_matrix[best_decision, 0]
            actual_eng = raw_matrix[best_decision, 1]

            if actual_lat <= task["deadline"]:
                self.nodes[chosen_node]["task_completed"] += 1

            battery_drain = actual_eng * 5.0
            self.battery = max(0.0, self.battery - battery_drain)

            fw_total_lat += actual_lat
            fw_total_eng += actual_eng

            history["task_id"].append(task["id"])
            history["battery"].append(self.battery)
            history["weights"].append(weights)
            history["decisions"].append(chosen_node)
            history["latency"].append(actual_lat)
            history["energy"].append(actual_eng)
            history["scores"].append(best_score)
            history["req_security"].append(task["security_req"])
            history["deadlines"].append(task["deadline"])
            history["drop_reason"].append("N/A (Successfully Allocated)")
            history.setdefault("reliability", []).append(
                self.get_reliability(chosen_node)
            )

            load_change = task["cpu_cycles"] / 50000
            self.nodes[chosen_node]["current_load"] += load_change
            self.nodes[chosen_node]["current_load"] = np.clip(
                self.nodes[chosen_node]["current_load"], 10, 95
            )

        return (
            history,
            base_local_lat,
            base_local_eng,
            fw_total_lat,
            fw_total_eng,
            failed_tasks,
        )


# =====================================================================
# STREAMLIT USER INTERFACE FRONTEND BUILD
# =====================================================================
st.title("⚡ Dynamic Multi-Constraint Task Offloading Dashboard")
st.markdown(
    "An interactive research interface for Mobile Edge Computing Optimization architectures."
)
st.divider()

# --- SIDEBAR CONTROLS ---
st.sidebar.header("🕹️ Environment Configuration")
enable_hw_detection = st.sidebar.toggle("🖥️ Auto-Detect Host Specs", value=True)

hw_profile = (
    HardwareTelemetryModule.get_system_hardware_profile()
    if enable_hw_detection
    else None
)
if hw_profile:
    st.sidebar.caption(f"""
**Machine Hardware**

CPU : {hw_profile['cpu_cores_physical']} Cores @ {hw_profile['cpu_freq_ghz']:.2f} GHz

CPU Load : {hw_profile['cpu_load_pct']:.1f}%

Available RAM : {hw_profile['ram_available_gb']} GB
""")
env_mode = st.sidebar.radio(
    "Select Data Source Environment:",
    [
        "Synthetic (Random Stream)",
        "Upload CSV Trace File",
        "Manual Task Override",
    ],
)

initial_batt = st.sidebar.slider(
    "Starting Mobile Device Battery (%)", 10.0, 100.0, 100.0
)

selected_environment = None

if env_mode == "Synthetic (Random Stream)":
    num_tasks = st.sidebar.slider("Number of tasks to generate", 5, 50, 20)
    selected_environment = SyntheticRandomEnvironment(total_tasks=num_tasks)
    st.sidebar.info(
        "Generates arbitrary random data profiles for streaming validation."
    )

elif env_mode == "Upload CSV Trace File":
    uploaded_file = st.sidebar.file_uploader("Upload your dataset (.csv)", type=["csv"])
    if uploaded_file is not None:
        df = pd.read_csv(uploaded_file)
        selected_environment = CSVUploadEnvironment(df)
        st.sidebar.success(f"Successfully loaded {len(df)} rows from trace file!")
    else:
        st.sidebar.warning(
            "Please upload a CSV file. Template expects: Data_Size_KB, CPU_Cycles, Deadline_Sec, Security_Requirement"
        )

elif env_mode == "Manual Task Override":
    st.sidebar.subheader("Configure Single Task Constraints")
    m_id = st.sidebar.number_input("Task ID", value=101)
    m_size = st.sidebar.slider("Data Size (KB)", 50, 1000, 350)
    m_cycles = st.sidebar.slider(
        "Computational Load (CPU Cycles)", 10000, 100000, 45000
    )
    m_deadline = st.sidebar.slider("Hard Execution Deadline (Seconds)", 0.05, 1.0, 0.5)
    m_sec = st.sidebar.slider("Required Security Privacy Level (1-5)", 1, 5, 3)
    m_priority = st.sidebar.selectbox(
        "Task Priority", ["Emergency", "High", "Normal", "Low"]
    )

    manual_task = {
        "id": m_id,
        "data_size": m_size,
        "cpu_cycles": m_cycles,
        "deadline": m_deadline,
        "security_req": m_sec,
        "priority": m_priority,
    }
    selected_environment = ManualInputEnvironment(manual_task)

# --- EXECUTION ENGINE BUTTON TRIGGER ---
if st.sidebar.button("🚀 Run Optimization Framework", type="primary"):
    if selected_environment is None:
        st.error("Error: Environment data source is missing or invalid.")
    else:
        engine = TaskOffloadingFrameworkEngine(
            selected_environment, initial_batt, hw_profile=hw_profile
        )
        history, b_lat, b_eng, f_lat, f_eng, failed = engine.evaluate()

        st.subheader("🎯 Final Offloading Decision")
        if env_mode == "Manual Task Override":
            decision = history["decisions"][-1]
            if decision == "Local":
                st.success("✅ Selected Node: LOCAL")
            elif decision == "Edge":
                st.success("🚀 Selected Node: EDGE SERVER")
            elif decision == "Cloud":
                st.info("☁️ Selected Node: CLOUD")
            else:
                st.error("❌ TASK DROPPED")
                st.info(f"ℹ️ **Cause of Task Drop:** {history['drop_reason'][-1]}")
        else:
            counts = pd.Series(history["decisions"]).value_counts()
            st.info(
                "Task Stream Allocation: "
                + ", ".join([f"{k}: {v}" for k, v in counts.items()])
            )
            if failed > 0:
                dropped_indices = [
                    i for i, d in enumerate(history["decisions"]) if d == "Dropped"
                ]
                st.info(
                    "ℹ️ **Cause of Drops Summary:**\n"
                    + "\n".join(
                        [
                            f"- **Task {history['task_id'][idx]}**: {history['drop_reason'][idx]}"
                            for idx in dropped_indices
                        ]
                    )
                )

        # --- RESULTS MAIN SCREEN DISPLAY ---
        st.subheader("📊 High-Level Performance Summary Metrics")
        col1, col2, col3, col4 = st.columns(4)

        # Compute metrics based on evaluated task history
        total_tasks_count = max(len(history["task_id"]), 1)
        completed_tasks_count = max(len(history["task_id"]) - failed, 1)

        baseline_avg_latency = b_lat / total_tasks_count
        framework_avg_latency = f_lat / completed_tasks_count

        lat_red = (
            ((baseline_avg_latency - framework_avg_latency) / baseline_avg_latency)
            * 100
            if baseline_avg_latency > 0
            else 0.0
        )
        baseline_energy = b_eng
        framework_energy = f_eng

        eng_saved = (
            ((baseline_energy - framework_energy) / baseline_energy) * 100
            if baseline_energy > 0
            else 0.0
        )

        col1.metric("Tasks Processed", f"{len(history['task_id'])}")
        col2.metric(
            "Avg Latency Reduction",
            f"{lat_red:.1f}%",
            help="Compared to baseline processing where everything runs locally.",
        )
        col3.metric(
            "Battery Energy Saved",
            f"{eng_saved:.1f}%",
            help="Calculated mobile terminal transmission vs computing drain.",
        )
        col4.metric(
            "Hard Failures / Drops",
            f"{failed}",
            delta=f"{failed} dropped",
            delta_color="inverse",
        )

        st.divider()
        st.subheader("📈 Allocation Grid Map (MINLP Mapping Selection)")

        fig3, ax3 = plt.subplots(figsize=(10, 2.5))
        color_map = {
            "Local": "#3498db",
            "Edge": "#2ecc71",
            "Cloud": "#f1c40f",
            "Dropped": "#e74c3c",
        }

        for idx, t_id in enumerate(history["task_id"]):
            decision = history["decisions"][idx]
            ax3.scatter(
                t_id,
                history["scores"][idx],
                color=color_map[decision],
                s=120,
                edgecolors="black",
                label=(
                    decision
                    if decision not in ax3.get_legend_handles_labels()[1]
                    else ""
                ),
            )
        ax3.set_xlabel("Task ID Sequence")
        ax3.set_ylabel("Aggregated Cost Score")
        ax3.grid(True, linestyle=":", alpha=0.5)
        ax3.legend(loc="upper right", bbox_to_anchor=(1.15, 1.0))
        st.pyplot(fig3)

        st.divider()

        # Formulate history logs into an interactive table
        log_text = "### 📋 Comprehensive Multi-Constraint Telemetry Log Matrix\n\n"

        for idx in range(len(history["task_id"])):
            req_sec = history["req_security"][idx]
            task_dead = history["deadlines"][idx]

            lat = history["latency"][idx]
            eng = history["energy"][idx]
            rel = history["reliability"][idx]

            risk_factor = (lat / task_dead) if task_dead > 0 else 1.0
            risk_str = (
                f"{risk_factor:.2f}"
                if history["decisions"][idx] != "Dropped"
                else "1.00 (MAX)"
            )

            log_text += (
                f"**[Task {history['task_id'][idx]:02d}]** — "
                f"Decision: **{history['decisions'][idx]}** | "
                f"Score: `{history['scores'][idx]:.3f}`\n"
                f"&nbsp;&nbsp;&nbsp;&nbsp;🔹 *Hard Filters:* Req Security:"
                f" **{req_sec}/5** | Max Deadline: **{task_dead:.2f}s**\n"
                f"&nbsp;&nbsp;&nbsp;&nbsp;🔸 *Optimized Metrics:* Latency:"
                f" `{lat:.4f}s` | Energy: `{eng:.4f}J` | Reliability:"
                f" `{rel*100:.1f}%` | Deadline Risk: `{risk_str}`\n"
            )
            if history["decisions"][idx] == "Dropped":
                log_text += f"&nbsp;&nbsp;&nbsp;&nbsp;⚠️ *Drop Cause:* {history['drop_reason'][idx]}\n"

            log_text += "--- \n"

        html_ready_log = log_text.replace("\n", "<br>")

        custom_scroll_html = f"""
        <div style="
            height: 400px; 
            overflow-y: auto; 
            padding: 15px; 
            border: 1px solid #dcdcdc; 
            border-radius: 8px; 
            background-color: #f9f9f9;
            font-family: monospace;
            color: #333333;
        ">
            {html_ready_log}
        </div>
        """

        st.markdown(custom_scroll_html, unsafe_allow_html=True)
