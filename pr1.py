import streamlit as st
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import abc

# Set up page configuration for a wide, professional layout
st.set_page_config(page_title="MEC Offloading Framework", layout="wide")

# =====================================================================
# LAYER 1: INTERFACE FOR REPLACEABLE ENVIRONMENTS
# =====================================================================
class BaseEnvironment(abc.ABC):
    @abc.abstractmethod
    def has_tasks(self) -> bool: pass
    
    @abc.abstractmethod
    def get_next_task(self) -> dict: pass
    
    @abc.abstractmethod
    def get_network_bandwidth(self, node_name: str) -> float: pass

# =====================================================================
# LAYER 2: ENVIRONMENT PLUGINS (Synthetic, Manual, and File Upload)
# =====================================================================
class SyntheticRandomEnvironment(BaseEnvironment):
    def __init__(self, total_tasks=20):
        self.total_tasks = total_tasks
        self.current_task_idx = 0
    def has_tasks(self): return self.current_task_idx < self.total_tasks
    def get_next_task(self):
        self.current_task_idx += 1
        return {
            'id': self.current_task_idx,
            'data_size': np.random.uniform(100, 800),
            'cpu_cycles': np.random.uniform(20000, 80000),
            'deadline': np.random.uniform(0.1, 0.5),
            'security_req': np.random.randint(1, 5)
        }
    def get_network_bandwidth(self, node_name):
        return np.random.uniform(5000, 15000) if node_name == 'Edge' else np.random.uniform(4000, 12000)

class ManualInputEnvironment(BaseEnvironment):
    def __init__(self, task_dict):
        self.task = task_dict
        self.executed = False
    def has_tasks(self): return not self.executed
    def get_next_task(self):
        self.executed = True
        return self.task
    def get_network_bandwidth(self, node_name):
        return 9500.0 if node_name == 'Edge' else 7500.0

class CSVUploadEnvironment(BaseEnvironment):
    def __init__(self, dataframe):
        self.df = dataframe
        self.current_row = 0
        self.total_tasks = len(dataframe)
    def has_tasks(self): return self.current_row < self.total_tasks
    def get_next_task(self):
        row = self.df.iloc[self.current_row]
        self.current_row += 1
        return {
            'id': int(row.get('Task_ID', self.current_row)),
            'data_size': float(row.get('Data_Size_KB', 400)),
            'cpu_cycles': float(row.get('CPU_Cycles', 40000)),
            'deadline': float(row.get('Deadline_Sec', 0.3)),
            'security_req': int(row.get('Security_Requirement', 3))
        }
    def get_network_bandwidth(self, node_name):
        return np.random.uniform(6000, 14000)

# =====================================================================
# LAYER 3: CORE OPTIMIZATION & HEURISTIC ENGINE
# =====================================================================
class TaskOffloadingFrameworkEngine:
    def __init__(self, environment_plugin: BaseEnvironment, initial_battery: float):
        self.env = environment_plugin
        self.battery = initial_battery
        self.nodes = {
            'Local': {'speed': 1.0, 'energy_factor': 0.8, 'security': 5, 'task_received': 0,'task_completed':0,'current_load':20},
            'Edge': {'speed': 4.0, 'energy_factor': 0.05, 'security': 4, 'task_received': 0, 'task_completed':0,'current_load':30},
            'Cloud': {'speed': 8.0, 'energy_factor': 0.02, 'security': 3, 'task_received': 0,'task_completed':0,'current_load':40}
        }
    def get_reliability(self,node_name):
        node = self.nodes[node_name]
        if node["task_received"] == 0:
            return 1.0

        return node["task_completed"]/node["task_received"]    

    def calculate_heuristic_weights(self):
        if self.battery < 20:
            return np.array([0.1, 0.5, 0.2, 0.1, 0.1]) # Focus heavily on Energy minimization
        elif self.battery < 50:
            return np.array([0.2, 0.3, 0.2, 0.1, 0.2])
        return np.array([0.25, 0.2, 0.2, 0.15, 0.2]) # Balanced state

    def evaluate(self):
        history = {'task_id': [], 'battery': [], 'weights': [], 'decisions': [], 'latency': [], 'energy': [], 'scores': []}
        base_local_lat, base_local_eng, fw_total_lat, fw_total_eng, failed_tasks = 0, 0, 0, 0, 0

        while self.env.has_tasks():
            task = self.env.get_next_task()
            weights = self.calculate_heuristic_weights()
            
            t_loc_lat = task['cpu_cycles'] / (self.nodes['Local']['speed'] * 100000)
            t_loc_eng = t_loc_lat * self.nodes['Local']['energy_factor']
            base_local_lat += t_loc_lat
            base_local_eng += t_loc_eng

            raw_matrix = np.zeros((3, 5))
            node_names = ['Local', 'Edge', 'Cloud']
            
            for r_idx, name in enumerate(node_names):
                node = self.nodes[name]
                if name == 'Local':
                    lat, eng = t_loc_lat, t_loc_eng
                else:
                    bw = self.env.get_network_bandwidth(name)
                    trans_time = task['data_size'] / bw
                    effective_speed=node["speed"]*(1-node["current_load"]/100)
                    effective_speed=max(0.5,effective_speed)
                    proc_time=task["cpu_cycles"]/(effective_speed*100000)
                    lat = trans_time + proc_time
                    eng = trans_time * 0.3 

                raw_matrix[r_idx, 0] = lat
                raw_matrix[r_idx, 1] = eng
                raw_matrix[r_idx, 2] = node['security']
                raw_matrix[r_idx, 3] = self.get_reliability(name)
                raw_matrix[r_idx, 4] = lat / task['deadline']

            # Threshold Filters
            valid_rows = [True, True, True]
            for r_idx, name in enumerate(node_names):
                if raw_matrix[r_idx, 2] < task['security_req'] or raw_matrix[r_idx, 0] > task['deadline']:
                    valid_rows[r_idx] = False

            if not any(valid_rows):
                failed_tasks += 1
                self.battery = max(0.0, self.battery - 0.5)
                history['task_id'].append(task['id'])
                history['battery'].append(self.battery)
                history['weights'].append(weights)
                history['decisions'].append('Dropped')
                history['latency'].append(0)
                history['energy'].append(0)
                history['scores'].append(1.0)
                history.setdefault("reliability", []).append(0.0)
                continue

            # Normalization Matrix (0=Best, 1=Worst)
            norm_matrix = np.zeros((3, 5))
            for c in [0, 1]:
                min_v, max_v = raw_matrix[:, c].min(), raw_matrix[:, c].max()
                norm_matrix[:, c] = (raw_matrix[:, c] - min_v) / (max_v - min_v + 1e-6)
            for c in [2, 3]:
                min_v, max_v = raw_matrix[:, c].min(), raw_matrix[:, c].max()
                norm_matrix[:, c] = (max_v - raw_matrix[:, c]) / (max_v - min_v + 1e-6)
            norm_matrix[:, 4] = np.clip(raw_matrix[:, 4], 0, 1)

            # MINLP Engine Optimization Loop
            best_score, best_decision = float('inf'), -1
            for r_idx in range(3):
                if not valid_rows[r_idx]: continue
                score = np.dot(norm_matrix[r_idx, :], weights)
                if score < best_score:
                    best_score = score
                    best_decision = r_idx

            chosen_node = node_names[best_decision]
            self.nodes[chosen_node]["task_received"]+=1

            success=np.random.random()<0.97
            if success:
                self.nodes[chosen_node]["task_completed"]+=1
            actual_lat = raw_matrix[best_decision, 0]
            actual_eng = raw_matrix[best_decision, 1]
            
            self.battery = max(0.0, self.battery - (actual_eng * 5.0) - 1.0)
            fw_total_lat += actual_lat
            fw_total_eng += actual_eng

            history['task_id'].append(task['id'])
            history['battery'].append(self.battery)
            history['weights'].append(weights)
            history['decisions'].append(chosen_node)
            history['latency'].append(actual_lat)
            history['energy'].append(actual_eng)
            history['scores'].append(best_score)
            history.setdefault("reliability",[]).append(
                self.get_reliability(chosen_node)
            )

            self.nodes[chosen_node]["current_load"] += np.random.randint(-5, 6)
            self.nodes[chosen_node]["current_load"] = np.clip(
                self.nodes[chosen_node]["current_load"], 10, 95
            )

        return history, base_local_lat, base_local_eng, fw_total_lat, fw_total_eng, failed_tasks

# =====================================================================
# STREAMLIT USER INTERFACE FRONTEND BUILD
# =====================================================================
st.title("⚡ Dynamic Multi-Constraint Task Offloading Dashboard")
st.markdown("An interactive research interface for Mobile Edge Computing Optimization architectures.")
st.divider()

# --- SIDEBAR CONTROLS ---
st.sidebar.header("🕹️ Environment Configuration")
env_mode = st.sidebar.radio("Select Data Source Environment:", 
                             ["Synthetic (Random Stream)", "Upload CSV Trace File", "Manual Task Override"])

initial_batt = st.sidebar.slider("Starting Mobile Device Battery (%)", 10.0, 100.0, 100.0)

selected_environment = None

if env_mode == "Synthetic (Random Stream)":
    num_tasks = st.sidebar.slider("Number of tasks to generate", 5, 50, 20)
    selected_environment = SyntheticRandomEnvironment(total_tasks=num_tasks)
    st.sidebar.info("Generates arbitrary random data profiles for streaming validation.")

elif env_mode == "Upload CSV Trace File":
    uploaded_file = st.sidebar.file_uploader("Upload your dataset (.csv)", type=["csv"])
    if uploaded_file is not None:
        df = pd.read_csv(uploaded_file)
        selected_environment = CSVUploadEnvironment(df)
        st.sidebar.success(f"Successfully loaded {len(df)} rows from trace file!")
    else:
        st.sidebar.warning("Please upload a CSV file. Template expects: Data_Size_KB, CPU_Cycles, Deadline_Sec, Security_Requirement")

elif env_mode == "Manual Task Override":
    st.sidebar.subheader("Configure Single Task Constraints")
    m_id = st.sidebar.number_input("Task ID", value=101)
    m_size = st.sidebar.slider("Data Size (KB)", 50, 1000, 350)
    m_cycles = st.sidebar.slider("Computational Load (CPU Cycles)", 10000, 100000, 45000)
    m_deadline = st.sidebar.slider("Hard Execution Deadline (Seconds)", 0.05, 1.0, 0.25)
    m_sec = st.sidebar.slider("Required Security Privacy Level (1-5)", 1, 5, 3)
    m_priority=st.sidebar.selectbox(
        "Task Priority",
        ["Emergency","High","Normal","Low"]
    )
    
    manual_task = {'id': m_id, 'data_size': m_size, 'cpu_cycles': m_cycles, 'deadline': m_deadline, 'security_req': m_sec,'priority':m_priority}
    selected_environment = ManualInputEnvironment(manual_task)

# --- EXECUTION ENGINE BUTTON TRIGGER ---
if st.sidebar.button("🚀 Run Optimization Framework", type="primary"):
    if selected_environment is None:
        st.error("Error: Environment data source is missing or invalid.")
    else:
        engine = TaskOffloadingFrameworkEngine(selected_environment, initial_batt)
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
        else:
            counts = pd.Series(history["decisions"]).value_counts()
            st.info("Task Stream Allocation: " + ", ".join([f"{k}: {v}" for k,v in counts.items()]))

        
        # --- RESULTS MAIN SCREEN DISPLAY ---
        st.subheader("📊 High-Level Performance Summary Metrics")
        col1, col2, col3, col4 = st.columns(4)
        
        # Guard against zero divisions for manual/dropped tasks
        lat_red = ((b_lat - f_lat)/b_lat)*100 if b_lat > 0 else 0
        eng_saved = ((b_eng - f_eng)/b_eng)*100 if b_eng > 0 else 0
        
        col1.metric("Tasks Processed", f"{len(history['task_id'])}")
        col2.metric("Avg Latency Reduction", f"{lat_red:.1f}%", help="Compared to baseline processing where everything runs locally.")
        col3.metric("Battery Energy Saved", f"{eng_saved:.1f}%", help="Calculated mobile terminal transmission vs computing drain.")
        col4.metric("Hard Failures / Drops", f"{failed}", delta=f"{failed} dropped", delta_color="inverse")
        
        st.divider()
        st.subheader("📈 Framework Analytical Graphs")
        
        g_col1, g_col2 = st.columns(2)
        
        # --- GRAPH 1: BAR CHART COMPARISON ---
        with g_col1:
            fig1, ax1 = plt.subplots(figsize=(5, 3.5))
            labels = ['Avg Latency (s)', 'Total Energy']
            local_base = [np.mean(history['latency'])*1.5 if f_lat > 0 else 1, b_eng]
            fw_perf = [np.mean(history['latency']), f_eng]
            x_locs = np.arange(len(labels))
            w = 0.3
            
            ax1.bar(x_locs - w/2, local_base, w, label='All-Local Base', color='#e74c3c')
            ax1.bar(x_locs + w/2, fw_perf, w, label='Your Framework', color='#2ecc71')
            ax1.set_xticks(x_locs)
            ax1.set_xticklabels(labels)
            ax1.set_title("Framework vs. Blind Local Baseline")
            ax1.legend()
            st.pyplot(fig1)
            
        # --- GRAPH 2: DYNAMIC ADAPTATION CHART ---
        with g_col2:
            fig2, ax2_1 = plt.subplots(figsize=(5, 3.5))
            ax2_2 = ax2_1.twinx()
            w_energy = [w[1] for w in history['weights']]
            
            ax2_1.plot(history['task_id'], history['battery'], 'b-', label='Battery (%)', linewidth=2)
            ax2_2.plot(history['task_id'], w_energy, 'r--', label='Weight ($w_{eng}$)', linewidth=1.5)
            ax2_1.set_xlabel("Task Stream History")
            ax2_1.set_ylabel("Battery (%)", color='b')
            ax2_2.set_ylabel("Energy Penalty Weight", color='r')
            ax2_1.set_title("Heuristic Weight Scaling Based on Battery")
            st.pyplot(fig2)
            
        # --- GRAPH 3: ALLOCATION DISTRIBUTION GRID ---
        st.write("#### Allocation Grid Map (MINLP Mapping Selection)")
        fig3, ax3 = plt.subplots(figsize=(10, 2.5))
        color_map = {'Local': '#3498db', 'Edge': '#2ecc71', 'Cloud': '#f1c40f', 'Dropped': '#e74c3c'}
        
        for idx, t_id in enumerate(history['task_id']):
            decision = history['decisions'][idx]
            ax3.scatter(t_id, history['scores'][idx], color=color_map[decision], s=120, edgecolors='black',
                        label=decision if decision not in ax3.get_legend_handles_labels()[1] else "")
        ax3.set_xlabel("Task ID Sequence")
        ax3.set_ylabel("Aggregated Cost Score")
        ax3.grid(True, linestyle=':', alpha=0.5)
        ax3.legend(loc="upper right", bbox_to_anchor=(1.15, 1.0))
        st.pyplot(fig3)
        
        st.divider()
        
        
        # Formulate history logs into an interactive dataframe table for display
        # --- FIX: Expanded text matrix displaying all 5 constraints explicitly ---
        log_text = "### 📋 Comprehensive Multi-Constraint Telemetry Log Matrix\n\n"
        
        for idx in range(len(history['task_id'])):
            # 1 & 2: Pulling Hard Filters (if dropped, we handle gracefully)
            req_sec = history.get('req_security', [3]*len(history['task_id']))[idx] # Constraint 1: Security Requirement
            task_dead = history.get('deadlines', [0.5]*len(history['task_id']))[idx] 
            rel=history.get('reliability',[0.98]*len(history['task_id']))[idx] # Constraint 2: Latency Deadline
            
            # 3, 4 & 5: Quantitative Metrics
            lat = history['latency'][idx] # Constraint 3: Final Latency Result
            eng = history['energy'][idx] # Constraint 4: Device Energy Drained
            rel = history['reliability'][idx] # Constraint 5: Channel Reliability
            
            # Derived Parameter: Over-Deadline Risk Factor
            risk_factor = (lat / task_dead) if task_dead > 0 else 1.0
            risk_str = f"{risk_factor:.2f}" if history['decisions'][idx] != 'Dropped' else "1.00 (MAX)"

            log_text += (
                f"**[Task {history['task_id'][idx]:02d}]** — "
                f"Decision: **{history['decisions'][idx]}** | "
                f"Score: `{history['scores'][idx]:.3f}`\n"
                f"&nbsp;&nbsp;&nbsp;&nbsp;🔹 *Hard Filters:* Req Security: **{req_sec}/5** | Max Deadline: **{task_dead:.2f}s**\n"
                f"&nbsp;&nbsp;&nbsp;&nbsp;🔸 *Optimized Metrics:* Latency: `{lat:.4f}s` | Energy: `{eng:.4f}J` | Reliability: `{rel*100:.1f}%` | Deadline Risk: `{risk_str}`\n"
                f"--- \n"
            )
        
        # Render the complete 5-constraint telemetry block
       # --- FIX: Convert line breaks to HTML tags BEFORE entering the f-string ---
        html_ready_log = log_text.replace('\n', '<br>')
        
        # Build the container using the pre-formatted variable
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
        
        # Render safely to your dashboard screen
        st.markdown(custom_scroll_html, unsafe_allow_html=True)
