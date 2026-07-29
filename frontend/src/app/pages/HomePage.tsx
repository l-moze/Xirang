// 首页 / 空白态：说明产品用途 + 直接创建任务 + 诚实的能力边界。
// 不是“暂无任务”占位页：主入口就是创建表单本身。

import { useNavigate } from "react-router";
import { Boxes, ShieldCheck, Waypoints } from "lucide-react";
import { AppShell } from "../AppShell";
import { CreateTaskForm } from "../../features/task-create/CreateTaskForm";
import { useCreateTask, type CreateFormValue } from "../../features/task-create/useCreateTask";
import { deriveTaskTitle } from "../../domain/recentTasks";
import { useRecentTasksStore } from "../recentTasksStore";

export function HomePage({ initialTask }: { initialTask?: string }) {
  const navigate = useNavigate();
  const controller = useCreateTask();
  const remember = useRecentTasksStore((state) => state.remember);
  const items = useRecentTasksStore((state) => state.items);

  const onCreated = (taskId: string, form: CreateFormValue) => {
    remember({
      taskId,
      title: deriveTaskTitle(form.task),
      createdAt: new Date().toISOString(),
      sourceKind: form.kind,
    });
    navigate(`/tasks/${taskId}`);
  };

  return (
    <AppShell title="新建任务">
      <div className="xr-main__scroll">
        <div className="xr-home">
          <section className="xr-home__intro">
            <h1>把一件事交给云端 Agent</h1>
            <p>
              提交自然语言任务后，Xirang 在隔离沙箱中运行自主 Agent：它自行决定命令、
              观察结果并持续推进，直到声明完成或触及预算上限。你可以全程观察执行轨迹、
              随时取消，并在成功后取回工作区产物。
            </p>
          </section>

          <CreateTaskForm
            controller={controller}
            onCreated={onCreated}
            initialTask={initialTask}
            autoFocus={items.length === 0}
          />

          <section className="xr-home__facts" aria-label="当前版本的能力边界">
            <div className="xr-fact">
              <Waypoints size={16} aria-hidden />
              <div>
                <strong>单轮自主执行</strong>
                <p>
                  任务开始后不能追加指令、纠正方向或人工接管——本版本没有 steering 与
                  审批通道。需要调整时请取消并以更明确的指令重新创建。
                </p>
              </div>
            </div>
            <div className="xr-fact">
              <Boxes size={16} aria-hidden />
              <div>
                <strong>产物是最终工作区</strong>
                <p>
                  只有成功收口的任务会导出 workspace.zip，默认保留 24 小时。
                  运行中不提供工作区读取，也没有权威 diff。
                </p>
              </div>
            </div>
            <div className="xr-fact">
              <ShieldCheck size={16} aria-hidden />
              <div>
                <strong>收口 ≠ 结果正确</strong>
                <p>
                  平台终态、Agent 的 finish 声明、产物验证是三件不同的事。
                  本版本未启用 verifier，成功只代表平台合法收口。
                </p>
              </div>
            </div>
          </section>
        </div>
      </div>
    </AppShell>
  );
}
