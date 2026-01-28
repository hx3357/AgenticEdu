"""
API接口测试
"""

import pytest
from fastapi.testclient import TestClient


class TestHealthEndpoints:
    """健康检查端点测试"""
    
    def test_root_endpoint(self, client: TestClient):
        """测试根路径"""
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert "name" in data
        assert "status" in data
        assert data["status"] == "running"
    
    def test_health_endpoint(self, client: TestClient):
        """测试健康检查"""
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"


class TestCourseEndpoints:
    """课程相关端点测试"""
    
    def test_list_courses_empty(self, client: TestClient):
        """测试获取空课程列表"""
        response = client.get("/api/v1/courses")
        assert response.status_code == 200
        assert isinstance(response.json(), list)
    
    def test_delete_nonexistent_course(self, client: TestClient):
        """测试删除不存在的课程"""
        response = client.delete("/api/v1/courses/nonexistent")
        assert response.status_code == 404


class TestAskEndpoints:
    """问答端点测试"""
    
    def test_ask_without_course(self, client: TestClient):
        """测试查询不存在的课程"""
        response = client.post("/api/v1/ask", json={
            "course_id": "nonexistent",
            "question": "测试问题"
        })
        assert response.status_code == 404
    
    def test_ask_validation(self, client: TestClient):
        """测试请求验证"""
        # 缺少必要字段
        response = client.post("/api/v1/ask", json={
            "question": "测试问题"
        })
        assert response.status_code == 422  # Validation Error


# pytest fixtures
@pytest.fixture
def client():
    """创建测试客户端"""
    from app.main import app
    with TestClient(app) as client:
        yield client

