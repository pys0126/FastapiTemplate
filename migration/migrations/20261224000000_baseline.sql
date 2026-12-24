-- 基线迁移：创建项目内置的用户表与系统请求/响应日志表。
-- 已有数据库可先执行 ./migrate.sh baseline 标记为已应用，再开始后续迁移。

CREATE TABLE IF NOT EXISTS `application_user` (
    `id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '主键',
    `update_datetime` DATETIME(6) NOT NULL COMMENT '更新时间',
    `create_datetime` DATETIME(6) NOT NULL COMMENT '创建时间',
    `username` VARCHAR(16) NULL DEFAULT NULL COMMENT '用户名',
    `nickname` VARCHAR(8) NULL DEFAULT NULL COMMENT '昵称',
    `password` VARCHAR(40) NULL DEFAULT NULL COMMENT '密码',
    `avatar` LONGTEXT NOT NULL COMMENT '头像URL',
    `intro` VARCHAR(250) NOT NULL COMMENT '个人简介',
    `is_disabled` BOOL NOT NULL DEFAULT FALSE COMMENT '是否禁用',
    `is_employee` BOOL NOT NULL DEFAULT FALSE COMMENT '是否员工账号',
    `is_superuser` BOOL NOT NULL DEFAULT FALSE COMMENT '是否超级管理员',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uid_application_user_username` (`username`),
    KEY `idx_application_user_nickname` (`nickname`),
    KEY `idx_application_user_is_disabled` (`is_disabled`),
    KEY `idx_application_user_is_employee` (`is_employee`),
    KEY `idx_application_user_is_superuser` (`is_superuser`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户表';

CREATE TABLE IF NOT EXISTS `system_request_log` (
    `id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '主键',
    `update_datetime` DATETIME(6) NOT NULL COMMENT '更新时间',
    `create_datetime` DATETIME(6) NOT NULL COMMENT '创建时间',
    `user_id` BIGINT NULL DEFAULT NULL COMMENT '用户ID',
    `request_body` LONGTEXT NULL COMMENT '请求体',
    `request_headers` LONGTEXT NULL COMMENT '请求头',
    `request_ip` VARCHAR(32) NULL DEFAULT NULL COMMENT '请求IP',
    `request_method` VARCHAR(8) NULL DEFAULT NULL COMMENT '请求方法',
    `request_path` VARCHAR(128) NULL DEFAULT NULL COMMENT '请求路径',
    `request_query` LONGTEXT NULL COMMENT '请求参数',
    `request_id` VARCHAR(36) NOT NULL COMMENT '请求ID',
    PRIMARY KEY (`id`),
    KEY `idx_system_request_log_user_id` (`user_id`),
    KEY `idx_system_request_log_request_id` (`request_id`),
    KEY `idx_system_request_log_request_path` (`request_path`),
    KEY `idx_system_request_log_request_method` (`request_method`),
    KEY `idx_system_request_log_request_ip` (`request_ip`),
    CONSTRAINT `fk_system_request_log_user_id` FOREIGN KEY (`user_id`)
        REFERENCES `application_user` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='请求日志表';

CREATE TABLE IF NOT EXISTS `system_response_log` (
    `id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '主键',
    `update_datetime` DATETIME(6) NOT NULL COMMENT '更新时间',
    `create_datetime` DATETIME(6) NOT NULL COMMENT '创建时间',
    `response_body` LONGTEXT NULL COMMENT '响应体',
    `response_headers` LONGTEXT NULL COMMENT '响应头',
    `request_id` VARCHAR(36) NOT NULL COMMENT '请求ID',
    PRIMARY KEY (`id`),
    KEY `idx_system_response_log_request_id` (`request_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='响应日志表';
