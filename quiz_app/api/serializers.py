"""Serialize quizzes and questions using the documented response fields."""

from rest_framework import serializers

from quiz_app.models import Question, Quiz

from .functions import create_quiz_from_url
from .utils import normalize_youtube_url


class QuestionSerializer(serializers.ModelSerializer):
    """Return question data without allowing edits through the quiz API."""

    class Meta:
        """Keep nested fields aligned with the read endpoint examples."""

        model = Question
        fields = ('id', 'question_title', 'question_options', 'answer')
        read_only_fields = fields


class QuizSerializer(serializers.ModelSerializer):
    """Return full quiz data and accept only metadata changes."""

    questions = QuestionSerializer(many=True, read_only=True)

    class Meta:
        """Expose documented fields with title and description editable."""

        model = Quiz
        fields = (
            'id', 'title', 'description', 'created_at', 'updated_at',
            'video_url', 'questions',
        )
        read_only_fields = (
            'id', 'created_at', 'updated_at', 'video_url', 'questions',
        )

    def validate(self, attrs):
        """Reject attempts to update anything except title and description."""
        unsupported = set(self.initial_data) - {'title', 'description'}
        if unsupported:
            raise serializers.ValidationError({
                name: 'This field cannot be updated.' for name in unsupported
            })
        return attrs


class CreatedQuestionSerializer(QuestionSerializer):
    """Include question timestamps in the documented creation response."""

    class Meta(QuestionSerializer.Meta):
        """Extend read fields only for the POST response."""

        fields = QuestionSerializer.Meta.fields + ('created_at', 'updated_at')
        read_only_fields = fields


class CreatedQuizSerializer(QuizSerializer):
    """Return the new quiz with timestamped questions."""

    questions = CreatedQuestionSerializer(many=True, read_only=True)


class QuizCreationSerializer(serializers.Serializer):
    """Accept only a YouTube URL and assign ownership on the server."""

    url = serializers.CharField(write_only=True, max_length=2048)

    def validate_url(self, value):
        """Reject unsupported links before running external services."""
        return normalize_youtube_url(value)

    def validate(self, attrs):
        """Reject client-provided ownership, content and unknown fields."""
        unsupported = set(self.initial_data) - {'url'}
        if unsupported:
            raise serializers.ValidationError({
                name: 'Only the URL can be supplied.' for name in unsupported
            })
        return attrs

    def create(self, validated_data):
        """Build and save a quiz for the authenticated request owner."""
        return create_quiz_from_url(
            validated_data['owner'], validated_data['url'],
        )
