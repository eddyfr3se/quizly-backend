"""Create and list owned quizzes and restrict detail operations."""

from rest_framework import status
from rest_framework.generics import (
    ListCreateAPIView, RetrieveUpdateDestroyAPIView,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from auth_app.api.permissions import HasTrustedOrigin
from quiz_app.models import Quiz

from .permissions import IsQuizOwner
from .serializers import (
    CreatedQuizSerializer, QuizCreationSerializer, QuizSerializer,
)


class QuizListView(ListCreateAPIView):
    """List owned quizzes or create one from a YouTube URL."""

    serializer_class = QuizSerializer
    permission_classes = [IsAuthenticated, HasTrustedOrigin]
    pagination_class = None
    http_method_names = ['get', 'post', 'head', 'options']

    def get_serializer_class(self):
        """Use a URL-only request serializer for quiz creation."""
        if self.request.method == 'POST':
            return QuizCreationSerializer
        return QuizSerializer

    def create(self, request, *args, **kwargs):
        """Create an owned quiz and return its documented response."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        quiz = serializer.save(owner=request.user)
        data = CreatedQuizSerializer(quiz).data
        return Response(data, status=status.HTTP_201_CREATED)

    def get_queryset(self):
        """Filter ownership and preload questions for nested serialization."""
        return Quiz.objects.filter(owner=self.request.user).prefetch_related(
            'questions',
        )


class QuizDetailView(RetrieveUpdateDestroyAPIView):
    """Read, partially update or delete a quiz after checking ownership."""

    serializer_class = QuizSerializer
    permission_classes = [IsAuthenticated, HasTrustedOrigin, IsQuizOwner]
    http_method_names = ['get', 'patch', 'delete', 'head', 'options']
    queryset = Quiz.objects.prefetch_related('questions')
