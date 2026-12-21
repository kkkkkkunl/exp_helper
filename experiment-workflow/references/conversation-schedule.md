# conversation-v1
按完整周期规划。priority 数字按锁定0、硬窗口1、截止或多依赖2、在研3、新计划4、辅助5。depends 填 id 或本批 work，共用 group。默认最近空闲半天含周末。指定 slot={date,period:上午或下午} 或 {date,time,end}，晚上须明确。deadline 同格式。条件未成立或缺依据 hold=true。delay 改期，只联动受影响依赖，未反馈保留。

同一任务重试沿用原 id 和 work。待核对时先查 tasks 和 events，用户明确为已有待办另建独立日程时用 op=plan、原 id、link=new 和 slot。不得用 op=new 重试排期。独立执行实例使用不同 context_id，重做用 redo。分别核对待办、已关联的本地日程和外部回执。待办保存或外部创建成功均不能证明本地已排期。
