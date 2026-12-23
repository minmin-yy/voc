-- 清理演示导入样例（source_voc_id 以 DEMO-IMPORT- 开头），恢复 1000 条演示数据
BEGIN;
DELETE FROM analysis_insight WHERE dataset_info_id IN (SELECT id FROM dataset_info WHERE source_voc_id LIKE 'DEMO-IMPORT-%');
DELETE FROM analysis_result  WHERE dataset_info_id IN (SELECT id FROM dataset_info WHERE source_voc_id LIKE 'DEMO-IMPORT-%');
DELETE FROM dataset_info WHERE source_voc_id LIKE 'DEMO-IMPORT-%';
COMMIT;
SELECT 'dataset_info', count(*), max(id) FROM dataset_info;
SELECT 'analysis_result', count(*) FROM analysis_result;
