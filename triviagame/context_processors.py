from django.conf import settings


def deployment_details(request):
    return {
        "COMMIT_HASH": settings.COMMIT_HASH,
        "DEPLOY_REF": settings.DEPLOY_REF,
        "PYTHON_VERSION": settings.PYTHON_VERSION,
        "DJANGO_VERSION": settings.DJANGO_VERSION,
    }
