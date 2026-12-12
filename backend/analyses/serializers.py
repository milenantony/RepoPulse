import re

from django.db import transaction
from rest_framework import serializers

from repositories.models import Repository

from .models import AnalysisJob


REPOSITORY_URL_PATTERN = re.compile(
    r"https://github\.com/"
    r"(?P<owner>[a-z0-9](?:[a-z0-9-]{0,37}[a-z0-9])?)/"
    r"(?P<name>[a-z0-9_.-]{1,100})/?",
    re.IGNORECASE | re.ASCII,
)


class AnalysisJobSerializer(serializers.ModelSerializer):
    repository_url = serializers.CharField(write_only=True, max_length=200)
    repository = serializers.CharField(source="repository.url", read_only=True)

    class Meta:
        model = AnalysisJob
        fields = [
            "id",
            "repository_url",
            "repository",
            "mode",
            "status",
            "created_at",
        ]
        read_only_fields = ["id", "status", "created_at"]

    def validate_repository_url(self, value):
        match = REPOSITORY_URL_PATTERN.fullmatch(value)
        if match is None or match["name"] in {".", ".."}:
            raise serializers.ValidationError(
                "Enter a GitHub repository URL such as https://github.com/django/django."
            )
        return f"https://github.com/{match['owner'].lower()}/{match['name'].lower()}"

    @transaction.atomic
    def create(self, validated_data):
        repository_url = validated_data.pop("repository_url")
        _, owner, name = repository_url.rsplit("/", 2)
        repository, _ = Repository.objects.get_or_create(owner=owner, name=name)
        return AnalysisJob.objects.create(repository=repository, **validated_data)