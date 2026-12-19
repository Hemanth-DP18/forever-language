"""Agent and task runtime operations for Forever."""
import copy
from .errors import RuntimeError as ForeverRuntimeError


class AgentRuntimeMixin:
    def _call_agent_builtin(self, name, arguments):
        if name == "agent":
            if len(arguments) != 3:
                raise ForeverRuntimeError("agent expects name, purpose, and allowed tools")
            agent_name, purpose, allowed = arguments
            if not isinstance(agent_name, str) or not agent_name:
                raise ForeverRuntimeError("agent name must be a non-empty string")
            if not isinstance(purpose, str) or not purpose:
                raise ForeverRuntimeError("agent purpose must be a non-empty string")
            if not isinstance(allowed, list) or any(not isinstance(item, str) or not item for item in allowed):
                raise ForeverRuntimeError("agent allowed tools must be a list of non-empty strings")
            if len(allowed) != len(set(allowed)):
                raise ForeverRuntimeError("agent allowed tools must not contain duplicates")
            return {"kind": "agent", "name": agent_name, "purpose": purpose,
                    "allowed_tools": list(allowed)}
        if name == "task_create":
            if len(arguments) != 2:
                raise ForeverRuntimeError("task_create expects an agent and input")
            agent, task_input = arguments
            if not isinstance(agent, dict) or agent.get("kind") != "agent":
                raise ForeverRuntimeError("task_create expects an agent definition")
            return {"kind": "task", "agent": agent["name"], "input": task_input,
                    "status": "pending", "result": None, "history": ["pending"]}
        if name == "task_update":
            if len(arguments) not in (2, 3):
                raise ForeverRuntimeError("task_update expects task, status, and optional result")
            task, status = arguments[:2]
            if not isinstance(task, dict) or task.get("kind") != "task":
                raise ForeverRuntimeError("task_update expects a task")
            if status not in ("running", "completed", "failed"):
                raise ForeverRuntimeError("task status must be running, completed, or failed")
            current = task.get("status")
            allowed_transitions = {"pending": ("running", "failed"),
                                   "running": ("completed", "failed")}
            if status not in allowed_transitions.get(current, ()):
                raise ForeverRuntimeError(f"invalid task status transition: {current} to {status}")
            task["status"] = status
            task["history"].append(status)
            if len(arguments) == 3:
                task["result"] = arguments[2]
            return task

        if name == "task_run_steps":
            if len(arguments) != 3:
                raise ForeverRuntimeError("task_run_steps expects agent, task, and a list of steps")
            agent, task, steps = arguments
            if not isinstance(agent, dict) or agent.get("kind") != "agent":
                raise ForeverRuntimeError("task_run_steps expects an agent definition")
            if not isinstance(task, dict) or task.get("kind") != "task":
                raise ForeverRuntimeError("task_run_steps expects a task")
            if task.get("agent") != agent.get("name"):
                raise ForeverRuntimeError("task belongs to a different agent")
            if task.get("status") != "pending":
                raise ForeverRuntimeError("only pending tasks can be run")
            if not isinstance(steps, list) or not steps:
                raise ForeverRuntimeError("task steps must be a non-empty list")
            for index, step in enumerate(steps):
                if not isinstance(step, dict) or set(step) != {"tool", "args"}:
                    raise ForeverRuntimeError("each task step must contain exactly tool and args")
                if not isinstance(step["tool"], str) or not isinstance(step["args"], list):
                    raise ForeverRuntimeError("task step tool must be text and args must be a list")
                for value in step["args"]:
                    if isinstance(value, dict) and "result_of" in value:
                        if set(value) != {"result_of"} or not isinstance(value["result_of"], int) or isinstance(value["result_of"], bool) or value["result_of"] < 0 or value["result_of"] >= index:
                            raise ForeverRuntimeError("task step result references must point to an earlier step")
            self._call_agent_builtin("task_update", [task, "running"])
            task["steps"] = []
            results = []
            for index, step in enumerate(steps):
                resolved_args = [copy.deepcopy(results[value["result_of"]]) if isinstance(value, dict) and "result_of" in value else value for value in step["args"]]
                try:
                    result = self._call_agent_builtin("agent_call", [agent, step["tool"], resolved_args])
                except ForeverRuntimeError as exc:
                    task["steps"].append({"index": index, "tool": step["tool"], "status": "failed", "error": str(exc)})
                    task["result"] = {"completed_steps": copy.deepcopy(results), "error": str(exc)}
                    self._call_agent_builtin("task_update", [task, "failed", task["result"]])
                    raise
                results.append(result)
                task["steps"].append({"index": index, "tool": step["tool"], "status": "completed", "result": result})
            self._call_agent_builtin("task_update", [task, "completed", results])
            return task
        if name == "task_run":
            if len(arguments) != 4:
                raise ForeverRuntimeError("task_run expects agent, task, tool name, and argument list")
            agent, task, tool_name, tool_args = arguments
            if not isinstance(agent, dict) or agent.get("kind") != "agent":
                raise ForeverRuntimeError("task_run expects an agent definition")
            if not isinstance(task, dict) or task.get("kind") != "task":
                raise ForeverRuntimeError("task_run expects a task")
            if task.get("agent") != agent.get("name"):
                raise ForeverRuntimeError("task belongs to a different agent")
            if task.get("status") != "pending":
                raise ForeverRuntimeError("only pending tasks can be run")
            self._call_agent_builtin("task_update", [task, "running"])
            try:
                result = self._call_agent_builtin("agent_call", [agent, tool_name, tool_args])
            except ForeverRuntimeError as exc:
                self._call_agent_builtin("task_update", [task, "failed", {"error": str(exc)}])
                raise
            self._call_agent_builtin("task_update", [task, "completed", result])
            return task
        if name == "agent_remember":
            if len(arguments) != 3:
                raise ForeverRuntimeError("agent_remember expects agent, key, and value")
            agent, key, value = arguments
            if not isinstance(agent, dict) or agent.get("kind") != "agent":
                raise ForeverRuntimeError("agent_remember expects an agent definition")
            if not isinstance(key, str) or not key:
                raise ForeverRuntimeError("agent memory key must be a non-empty string")
            memory = agent.setdefault("memory", {})
            if not isinstance(memory, dict):
                raise ForeverRuntimeError("agent memory must be a dictionary")
            memory[key] = value
            return value
        if name == "agent_recall":
            if len(arguments) not in (2, 3):
                raise ForeverRuntimeError("agent_recall expects agent, key, and optional default")
            agent, key = arguments[:2]
            if not isinstance(agent, dict) or agent.get("kind") != "agent":
                raise ForeverRuntimeError("agent_recall expects an agent definition")
            if not isinstance(key, str) or not key:
                raise ForeverRuntimeError("agent memory key must be a non-empty string")
            memory = agent.get("memory", {})
            if not isinstance(memory, dict):
                raise ForeverRuntimeError("agent memory must be a dictionary")
            return copy.deepcopy(memory.get(key, arguments[2] if len(arguments) == 3 else None))
        if name == "agent_memory":
            if len(arguments) != 1:
                raise ForeverRuntimeError("agent_memory expects one agent")
            agent = arguments[0]
            if not isinstance(agent, dict) or agent.get("kind") != "agent":
                raise ForeverRuntimeError("agent_memory expects an agent definition")
            memory = agent.get("memory", {})
            if not isinstance(memory, dict):
                raise ForeverRuntimeError("agent memory must be a dictionary")
            return copy.deepcopy(memory)
        if name == "agent_call":
            if len(arguments) != 3:
                raise ForeverRuntimeError("agent_call expects agent, tool name, and argument list")
            agent, tool_name, tool_args = arguments
            if not isinstance(agent, dict) or agent.get("kind") != "agent":
                raise ForeverRuntimeError("agent_call expects an agent definition")
            if not isinstance(tool_name, str):
                raise ForeverRuntimeError("tool name must be a string")
            if tool_name not in agent["allowed_tools"]:
                raise ForeverRuntimeError(f"Agent {agent['name']!r} is not allowed to use tool {tool_name!r}")
            if tool_name not in self.tools:
                raise ForeverRuntimeError(f"Host tool is not registered: {tool_name}")
            if not isinstance(tool_args, list):
                raise ForeverRuntimeError("tool argument list must be a list")
            if self.tool_call_count >= self.max_tool_calls:
                raise ForeverRuntimeError("agent tool-call limit reached")
            self.tool_call_count += 1
            try:
                return self.tools[tool_name](*tool_args)
            except Exception as exc:
                raise ForeverRuntimeError(f"Host tool {tool_name!r} failed: {exc}") from exc
        raise ForeverRuntimeError(f"Undefined agent operation: {name}")
