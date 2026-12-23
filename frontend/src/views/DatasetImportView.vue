<script setup lang="ts">
import { onUnmounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  fetchAnalysisJob,
  runComplaintAnalysis,
  uploadDatasetFile,
  type AnalysisJobStatus,
  type AnalysisRunResult,
  type ImportResult,
  type ImportRowError,
} from '../api'

const fileList = ref<File[]>([])
const uploading = ref(false)
const autoAnalyze = ref(true)
const result = ref<ImportResult | null>(null)
const errorRows = ref<ImportRowError[]>([])
const analyzing = ref(false)
const analysisResult = ref<AnalysisRunResult | null>(null)
const currentJob = ref<AnalysisJobStatus | null>(null)
let pollTimer: number | null = null

function stopPolling() {
  if (pollTimer !== null) {
    window.clearInterval(pollTimer)
    pollTimer = null
  }
}

onUnmounted(stopPolling)

function startJobPolling(jobId: string) {
  stopPolling()
  analyzing.value = true
  const poll = async () => {
    try {
      const job = await fetchAnalysisJob(jobId)
      currentJob.value = job
      if (job.status === 'completed' || job.status === 'failed') {
        stopPolling()
        analyzing.value = false
        analysisResult.value = {
          requested: job.total,
          analyzed: job.analyzed,
          failed: job.failed,
          remaining: job.remaining,
          errors: job.errors || [],
          job_id: job.job_id,
          status: job.status,
        }
        if (job.status === 'completed' && job.analyzed > 0) {
          ElMessage.success(`后台打标完成：成功 ${job.analyzed} 条，失败 ${job.failed} 条`)
        } else if (job.status === 'failed') {
          ElMessage.error(job.error_message || '后台打标任务失败')
        } else {
          ElMessage.info('没有待分析的数据')
        }
      }
    } catch {
      stopPolling()
      analyzing.value = false
    }
  }
  void poll()
  pollTimer = window.setInterval(poll, 1500)
}

function beforeUpload(file: File): boolean {
  const lower = file.name.toLowerCase()
  if (!lower.endsWith('.xlsx') && !lower.endsWith('.csv')) {
    ElMessage.error('仅支持 .xlsx 或 .csv 文件')
    return false
  }
  if (file.size > 20 * 1024 * 1024) {
    ElMessage.error('文件不能超过 20MB')
    return false
  }
  return true
}

async function handleAnalysis() {
  analyzing.value = true
  analysisResult.value = null
  currentJob.value = null
  try {
    const res = await runComplaintAnalysis(100, true)
    if (res.job_id) {
      ElMessage.info('已提交后台异步打标任务，正在实时同步进度…')
      startJobPolling(res.job_id)
      return
    }
    analysisResult.value = res
    if (res.analyzed > 0) {
      ElMessage.success(`已完成 ${res.analyzed} 条客诉分析`)
    } else if (res.failed > 0) {
      ElMessage.error('本批次分析失败，请查看错误详情')
    } else {
      ElMessage.info('没有待分析的数据')
    }
    analyzing.value = false
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { error?: string } } })?.response?.data?.error
    ElMessage.error(detail || '智能分析失败，请检查大模型配置和后端日志')
    analyzing.value = false
  }
}

function onFileChange(uploadFile: { raw: File }) {
  const raw = uploadFile.raw
  if (!beforeUpload(raw)) return
  fileList.value = [raw]
}

function onExceed() {
  ElMessage.warning('每次只能上传一个文件，请先移除再选择')
}

async function handleUpload() {
  const file = fileList.value[0]
  if (!file) {
    ElMessage.warning('请先选择 .xlsx 或 .csv 文件')
    return
  }
  uploading.value = true
  result.value = null
  errorRows.value = []
  try {
    const res = await uploadDatasetFile(file, autoAnalyze.value)
    result.value = res
    errorRows.value = res.errors || []
    if (res.imported > 0) {
      ElMessage.success(`成功导入 ${res.imported} 条记录`)
      if (res.analysis_job_id) {
        ElMessage.info('已自动触发后台打标任务，正在同步进度…')
        startJobPolling(res.analysis_job_id)
      }
    } else {
      ElMessage.warning('没有新数据被导入（可能已去重或存在格式错误）')
    }
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { error?: string } } })?.response?.data?.error
    ElMessage.error(detail || '导入失败，请检查后端服务是否正常')
  } finally {
    uploading.value = false
  }
}
</script>

<template>
  <div class="import-page">
    <el-card shadow="never">
      <template #header>
        <span>数据集导入</span>
      </template>

      <p class="tip">
        上传 <code>.xlsx</code> 或 <code>.csv</code> 文件（支持两行表头模板、含 <code>product_id</code> 的简化模板及赛题「原声明细」A–J 列表头），
        数据经自动去重、清洗与隐私脱敏后写入 <code>dataset_info</code> 表，并从商品目录补齐 SKU 与品类。
      </p>

      <el-upload
        drag
        :auto-upload="false"
        :limit="1"
        accept=".xlsx,.csv"
        :on-change="onFileChange"
        :on-exceed="onExceed"
        :file-list="fileList"
      >
        <el-icon class="el-icon--upload">
          <svg viewBox="0 0 1024 1024" width="64" height="64">
            <path fill="currentColor" d="M512 640c-20 0-40-8-54-23L231 384h102l70 70V128h218v326l70-70h102L566 617c-14 15-34 23-54 23zm256-384v512H256V256h128V128H128v768h768V128H640v128z"/>
          </svg>
        </el-icon>
        <div class="el-upload__text">
          将文件拖到此处，或<em>点击选择文件</em>
        </div>
        <template #tip>
          <div class="el-upload__tip">支持 .xlsx / .csv，大小不超过 20MB</div>
        </template>
      </el-upload>

      <div class="actions">
        <el-checkbox v-model="autoAnalyze">导入完成后自动启动后台 AI 打标</el-checkbox>
        <el-button type="primary" :loading="uploading" @click="handleUpload">
          {{ uploading ? '导入中…' : '开始导入' }}
        </el-button>
      </div>

      <div v-if="result" class="result">
        <el-descriptions :column="3" border>
          <el-descriptions-item label="读取总计">
            {{ result.total }}
          </el-descriptions-item>
          <el-descriptions-item label="成功导入">
            <el-tag type="success" size="small">{{ result.imported }}</el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="去重跳过">
            {{ result.skipped_dup ?? 0 }}
          </el-descriptions-item>
          <el-descriptions-item label="脱敏条数">
            {{ result.pii_masked ?? 0 }}
          </el-descriptions-item>
          <el-descriptions-item v-if="result.catalog_matched !== undefined" label="目录匹配">
            {{ result.catalog_matched }}
          </el-descriptions-item>
          <el-descriptions-item label="错误行">
            <el-tag v-if="errorRows.length" type="danger" size="small">
              {{ errorRows.length }}
            </el-tag>
            <span v-else>0</span>
          </el-descriptions-item>
        </el-descriptions>

        <el-table v-if="errorRows.length" :data="errorRows" border class="error-table">
          <el-table-column prop="row" label="行号" width="120" />
          <el-table-column prop="error" label="错误原因" />
        </el-table>
      </div>
    </el-card>

    <el-card shadow="never" class="analysis-card">
      <template #header>
        <span>客诉智能分析（后台异步队列）</span>
      </template>
      <p class="tip">
        使用当前配置的大模型（优先 <code>AGENT_*</code> / DeepSeek，其次 <code>MIMO_*</code>）与小家电规则引擎，
        对尚未生成结果的 <code>dataset_info</code> 数据进行异步批量结构化打标，并同步写入
        <code>analysis_result</code> 与观点级 <code>analysis_insight</code> 表。
      </p>
      <el-button type="success" :loading="analyzing" @click="handleAnalysis">
        {{ analyzing ? '后台打标进行中…' : '启动异步智能分析' }}
      </el-button>

      <div v-if="currentJob" class="job-progress">
        <div class="job-progress-meta">
          <span>任务状态：{{ currentJob.status }}</span>
          <span>已处理 {{ currentJob.processed }} / {{ currentJob.total }}（成功 {{ currentJob.analyzed }}，失败 {{ currentJob.failed }}）</span>
        </div>
        <el-progress
          :percentage="currentJob.progress_pct"
          :status="currentJob.status === 'failed' ? 'exception' : (currentJob.status === 'completed' ? 'success' : undefined)"
        />
      </div>

      <el-descriptions v-if="analysisResult" :column="4" border class="analysis-result">
        <el-descriptions-item label="本批读取">{{ analysisResult.requested }}</el-descriptions-item>
        <el-descriptions-item label="成功">
          <el-tag type="success" size="small">{{ analysisResult.analyzed }}</el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="失败">
          <el-tag :type="analysisResult.failed ? 'danger' : 'info'" size="small">{{ analysisResult.failed }}</el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="剩余">{{ analysisResult.remaining }}</el-descriptions-item>
      </el-descriptions>
      <el-table
        v-if="analysisResult?.errors.length"
        :data="analysisResult.errors"
        border
        class="error-table"
      >
        <el-table-column prop="dataset_info_id" label="数据 ID" width="120" />
        <el-table-column prop="error" label="错误原因" />
      </el-table>
    </el-card>
  </div>
</template>

<style scoped>
.import-page {
  max-width: 760px;
  margin: 0 auto;
}

.tip {
  color: #606266;
  line-height: 1.7;
}

.tip code {
  background: #f4f4f5;
  padding: 2px 6px;
  border-radius: 4px;
}

.actions {
  margin-top: 16px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.result {
  margin-top: 20px;
}

.error-table {
  margin-top: 16px;
}

.analysis-card {
  margin-top: 20px;
}

.job-progress {
  margin-top: 16px;
}

.job-progress-meta {
  display: flex;
  justify-content: space-between;
  font-size: 13px;
  color: #606266;
  margin-bottom: 6px;
}

.analysis-result {
  margin-top: 20px;
}
</style>
