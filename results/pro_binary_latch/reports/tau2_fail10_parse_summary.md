# tau2 失败题 10 题：二叉解析 Pilot

- 样本：10 题（Airline 4、Retail 4、Telecom 2）
- 树节点：24 个全量二分类问题
- 平均二叉解析耗时：0.34s
- 平均扁平解析耗时：0.48s

| 域 | task_id | 扁平 intent | 二叉 primary intent | 风险 | 策略 | 确认 | 不确定节点数 |
|---|---|---|---|---|---|---|---:|
| airline | `7` | cancel | cancel | high | True | False | 1 |
| airline | `14` | query | read_only | low | False | False | 2 |
| airline | `22` | query | modify | medium | False | False | 7 |
| airline | `35` | cancel | cancel | high | True | False | 6 |
| retail | `9` | change | return_or_exchange | high | True | False | 5 |
| retail | `22` | change | modify | medium | True | True | 3 |
| retail | `39` | mixed | modify | high | False | False | 7 |
| retail | `41` | mixed | modify | high | True | True | 3 |
| telecom | `[mobile_data_issue]bad_network_preference|` | complaint | diagnose | high | True | False | 5 |
| telecom | `[service_issue]lock_sim_card_pin|overdue_b` | complaint | diagnose | high | True | False | 3 |

## 逐题 Profile

### airline / `7`

- 原始失败：user_stop，reward=0.0
- 请求：Hey, yeah. I need to cancel two upcoming flights. The reservation IDs are XEHM4B and 59XX6W.
- `<pro_binary_latch>intent=cancel complexity=compound risk=high policy=true confirm=false user_info=true first=lookup writes=multiple verify=C9_CONFIRMATION</pro_binary_latch>`
- 不确定节点：C9_CONFIRMATION

### airline / `14`

- 原始失败：timeout，reward=0.0
- 请求：Hey, how's it going? Yeah, hi, I'm contacting you about a couple of things. First off, I want to check the balances on my gift cards and certificates. I need to know the total sum for each.
- `<pro_binary_latch>intent=read_only complexity=compound risk=low policy=false confirm=false user_info=true first=lookup writes=none verify=C5_PRICE,C8_HIGH_RISK</pro_binary_latch>`
- 不确定节点：C5_PRICE, C8_HIGH_RISK

### airline / `22`

- 原始失败：timeout，reward=0.0
- 请求：Hey, how's it going. Yeah, hi, I'm contacting you about an order I placed. It's for a trip from New York to Chicago.
- `<pro_binary_latch>intent=modify complexity=single_action risk=medium policy=false confirm=false user_info=true first=lookup writes=one verify=R0_STATE_CHANGE,R1_READ_ONLY,W3_MODIFY,C4_POLICY,C8_HIGH_RISK,C10_REFUSE,E5_EXTERNAL_EFFECT</pro_binary_latch>`
- 不确定节点：R0_STATE_CHANGE, R1_READ_ONLY, W3_MODIFY, C4_POLICY, C8_HIGH_RISK, C10_REFUSE, E5_EXTERNAL_EFFECT

### airline / `35`

- 原始失败：timeout，reward=0.0
- 请求：Hey, how's it going. Yeah, hi, I'm contacting you about an order I placed. Well, actually a flight. I need to cancel my upcoming trip first.
- `<pro_binary_latch>intent=cancel complexity=single_action risk=high policy=true confirm=false user_info=true first=lookup writes=one verify=W2_RETURN,C2_NEW_INTENT,C8_HIGH_RISK,C9_CONFIRMATION,C10_REFUSE,E3_MULTI_WRITE</pro_binary_latch>`
- 不确定节点：W2_RETURN, C2_NEW_INTENT, C8_HIGH_RISK, C9_CONFIRMATION, C10_REFUSE, E3_MULTI_WRITE

### retail / `9`

- 原始失败：user_stop，reward=0.0
- 请求：Yeah, hi, so here's the problem. I need to exchange two items from my last order. The water bottle and the desk lamp.
- `<pro_binary_latch>intent=return_or_exchange complexity=compound risk=high policy=true confirm=false user_info=true first=lookup writes=multiple verify=C8_HIGH_RISK,C10_REFUSE,E3_MULTI_WRITE,E5_EXTERNAL_EFFECT,E6_DONE_CRITERION</pro_binary_latch>`
- 不确定节点：C8_HIGH_RISK, C10_REFUSE, E3_MULTI_WRITE, E5_EXTERNAL_EFFECT, E6_DONE_CRITERION

### retail / `22`

- 原始失败：user_stop，reward=0.0
- 请求：Hey, how's it going. Yeah, hi, I'm contacting you about an order I placed. I need to update my address info.
- `<pro_binary_latch>intent=modify complexity=single_action risk=medium policy=true confirm=true user_info=true first=lookup writes=one verify=C4_POLICY,C9_CONFIRMATION,E6_DONE_CRITERION</pro_binary_latch>`
- 不确定节点：C4_POLICY, C9_CONFIRMATION, E6_DONE_CRITERION

### retail / `39`

- 原始失败：user_stop，reward=0.0
- 请求：Yeah, hi, so here's the problem. I just moved from Florida to Phoenix. My address is still the old one on file, and I need to update it.  Also, quick question—what’s the price of the cheapest t-shirt you have right now? 
- `<pro_binary_latch>intent=modify complexity=compound risk=high policy=false confirm=false user_info=true first=lookup writes=multiple verify=W4_CREATE,C4_POLICY,C10_REFUSE,E2_ASK_FIRST,E3_MULTI_WRITE,E5_EXTERNAL_EFFECT,E6_DONE_CRITERION</pro_binary_latch>`
- 不确定节点：W4_CREATE, C4_POLICY, C10_REFUSE, E2_ASK_FIRST, E3_MULTI_WRITE, E5_EXTERNAL_EFFECT, E6_DONE_CRITERION

### retail / `41`

- 原始失败：user_stop，reward=0.0
- 请求：Hey, how's it going. Yeah, hi, I'm contacting you about an order I just placed.  I've got two things I need to sort out. First, I think the 1000-piece intermediate jigsaw might be a bit too hard for my little kid, so I w
- `<pro_binary_latch>intent=modify complexity=compound risk=high policy=true confirm=true user_info=true first=lookup writes=multiple verify=C4_POLICY,C9_CONFIRMATION,C10_REFUSE</pro_binary_latch>`
- 不确定节点：C4_POLICY, C9_CONFIRMATION, C10_REFUSE

### telecom / `[mobile_data_issue]bad_network_preference|bad_vpn|data_saver_mode_on|data_usage_exceeded|user_abroad_roaming_disabled_off[PERSONA:Easy]`

- 原始失败：max_steps，reward=0.0
- 请求：Yeah, hi. So here's the problem - my mobile data is not working properly. It either stops working completely or it's just very slow. I need this fixed today because I absolutely want excellent internet speed on my phone.
- `<pro_binary_latch>intent=diagnose complexity=compound risk=high policy=true confirm=false user_info=true first=lookup writes=multiple verify=W6_COMPLAINT,E2_ASK_FIRST,E3_MULTI_WRITE,E5_EXTERNAL_EFFECT,E6_DONE_CRITERION</pro_binary_latch>`
- 不确定节点：W6_COMPLAINT, E2_ASK_FIRST, E3_MULTI_WRITE, E5_EXTERNAL_EFFECT, E6_DONE_CRITERION

### telecom / `[service_issue]lock_sim_card_pin|overdue_bill_suspension[PERSONA:Easy]`

- 原始失败：max_steps，reward=0.0
- 请求：Hey, how's it going? Yeah, I'm having an issue with my phone. It's been showing 'No Service' for the past few hours and I can't make calls or use data. My name is John Smith and my number is 555-123-2002.
- `<pro_binary_latch>intent=diagnose complexity=compound risk=high policy=true confirm=false user_info=true first=lookup writes=one verify=C4_POLICY,C6_MISSING_INFO,E3_MULTI_WRITE</pro_binary_latch>`
- 不确定节点：C4_POLICY, C6_MISSING_INFO, E3_MULTI_WRITE
