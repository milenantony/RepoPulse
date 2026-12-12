from django.db import models

# Create your models here.
from django.db import models


class Repository(models.Model):
    owner = models.CharField(max_length=39)
    name = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "name"],
                name="unique_repository_owner_name",
            ),
        ]

    @property
    def url(self):
        return f"https://github.com/{self.owner}/{self.name}"

    def __str__(self):
        return f"{self.owner}/{self.name}"