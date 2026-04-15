"""
Permiso requireAdmin: solo usuarios con role=admin pueden acceder.
CS-SSD: autorización verificada en backend, no solo frontend.
"""
from rest_framework import permissions


class IsAdminUser(permissions.BasePermission):
    """Solo permite acceso a usuarios con role=admin."""

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        return request.user.is_admin()
