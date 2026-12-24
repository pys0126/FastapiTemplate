-- 回滚基线迁移：按外键依赖顺序删除项目内置表。

DROP TABLE IF EXISTS `system_response_log`;
DROP TABLE IF EXISTS `system_request_log`;
DROP TABLE IF EXISTS `application_user`;
