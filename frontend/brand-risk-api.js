// 行动中心数据：全部来自后端接口（/analysis/action-overview、/analysis/brand/dashboard、/qa/questions、/actions），不在前端编造数值。
export function buildBrandRiskAnalysis(apiData) {
  const dashboards = apiData.analysisDashboardData || {};
  const brand = dashboards.brand || {};
  const orders = dashboards.orders || {};
  const semantic = dashboards.semantic || {};
  const topProducts = apiData.topCategories || [];
  const ov = apiData.actionOverview || {};
  const leaves = [];
  const collect = nodes => (nodes || []).forEach(node => {
    if (node.children?.length) collect(node.children);
    else leaves.push(node);
  });
  collect(apiData.tagData?.brand || []);
  const evidence = leaves.flatMap(node => node.complaints || []).filter(item => item?.text);
  const tags = (brand.tags || []).slice(0, 4);
  const platforms = (ov.platforms || []).map(p => p.platform).slice(0, 6);
  const total = Number(ov.judgement?.sampleSize || brand.summary?.total || evidence.length || 0);
  // 优先行动：后端按风险 TOP 计算（数量 × 严重度 × 增速，安全置顶）
  const riskActions = (ov.priorityActions || []).map((item, index) => ({ id: 'risk-' + index, ...item }));
  const qaQuestions = apiData.qaQuestions || [];
  const questions = qaQuestions.length
    ? qaQuestions.map(item => ({
        id: item.id ?? null,
        question: item.question,
        context: [item.category_l1, item.category_l2, item.category_l3].filter(Boolean).join(' / ') || item.sku || '问大家',
        repeatCount: item.answer_count || 0,
        signal: item.platform || '未知渠道',
        answers: item.answers || [],
        sku: item.sku,
      }))
    : Array.from({ length: Math.min(8, Math.max(1, evidence.length)) }, (_, index) => {
        const item = evidence[index] || {};
        return {
          id: item.id ?? null,
          question: item.text || tags[index] || '请人工核验品牌风险证据',
          context: topProducts[index]?.name || leaves[index]?.label || '品牌营销维度',
          repeatCount: Math.max(1, evidence.filter(row => row.source === item.source).length),
          signal: item.source || '品牌客诉',
          time: item.time || null,
          answers: item.qa_answers || []
        };
      });
  // 行动执行：来自真实行动卡（状态 → 进度）
  const tasks = (ov.tasks || []).map(item => ({ title: item.title, status: item.status, owner: item.owner || '待分派', progress: item.progress, result: item.result }));
  return {
    filters: { periods: ['近30天', '近7天', '本季度'], categories: ['全部品类', ...topProducts.slice(0, 5).map(item => item.name)], platforms: ['全部平台', ...platforms] },
    overview: {
      judgement: { title: ov.judgement?.title || '本期核心判断', summary: ov.judgement?.summary || '暂无数据', sampleSize: total },
      kpis: ov.kpis || [],
      trend: { labels: ov.trend?.labels || [], values: ov.trend?.values || [] },
      heatmap: { issues: ov.heatmap?.issues || [], rows: ov.heatmap?.rows || [] },
      priorityActions: riskActions, questions: questions.slice(0, 3), tasks
    },
    questions, tasks,
    campaignKpis: [
      { label: '渠道营销维度原声', value: Number(brand.summary?.total || 0).toLocaleString('zh-CN'), note: '来自渠道与营销看板' },
      { label: '订单交易维度原声', value: Number(orders.summary?.total || 0).toLocaleString('zh-CN'), note: orders.summary?.peakSecondary ? '最集中：' + orders.summary.peakSecondary : '订单接口' },
      { label: '语义高频主题', value: semantic.tags?.[0] || '—', note: '来自语义分析接口' },
      { label: '活动因果判断', value: '待接入', note: '缺少活动事件与曝光分母' }
    ],
    dataGaps: ['营销活动、达人、直播场次、素材和宣传卖点的唯一 ID 与生效时间', '问大家的提问量、回答数、点赞数、官方回复状态和响应时长', '订单量、曝光量、退款率和转化率等分母数据', '行动任务的负责人、审批状态、截止时间、交付物、基线和实际结果']
  };
}
