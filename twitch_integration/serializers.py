from rest_framework import serializers


class TwitchChannelResultSerializer(serializers.Serializer):
    id = serializers.CharField()
    name = serializers.CharField()
    login = serializers.CharField()
    game = serializers.CharField(allow_blank=True)
    title = serializers.CharField(allow_blank=True)
    is_live = serializers.BooleanField()
    thumbnail = serializers.URLField(allow_blank=True)
    url = serializers.URLField()


class TwitchChannelSearchResponseSerializer(serializers.Serializer):
    query = serializers.CharField()
    count = serializers.IntegerField()
    mode = serializers.CharField()
    streamers = TwitchChannelResultSerializer(many=True)


class TwitchGameResultSerializer(serializers.Serializer):
    id = serializers.CharField()
    name = serializers.CharField()
    box_art_url = serializers.CharField(allow_blank=True)


class TwitchGameSearchResponseSerializer(serializers.Serializer):
    query = serializers.CharField()
    count = serializers.IntegerField()
    mode = serializers.CharField()
    games = TwitchGameResultSerializer(many=True)


class TwitchLiveStreamSerializer(serializers.Serializer):
    title = serializers.CharField()
    game_name = serializers.CharField(allow_blank=True)
    viewer_count = serializers.IntegerField()
    started_at = serializers.CharField()


class TwitchStreamerDetailSerializer(serializers.Serializer):
    id = serializers.CharField()
    login = serializers.CharField()
    display_name = serializers.CharField()
    description = serializers.CharField(allow_blank=True)
    broadcaster_type = serializers.CharField(allow_blank=True)
    profile_image_url = serializers.CharField(allow_blank=True)
    url = serializers.URLField()
    is_live = serializers.BooleanField()
    live_stream = TwitchLiveStreamSerializer(allow_null=True)


class TwitchVideoSerializer(serializers.Serializer):
    id = serializers.CharField()
    title = serializers.CharField()
    url = serializers.URLField()
    view_count = serializers.IntegerField()
    duration = serializers.CharField()
    created_at = serializers.CharField()


class TwitchClipSerializer(serializers.Serializer):
    id = serializers.CharField()
    title = serializers.CharField()
    url = serializers.URLField()
    view_count = serializers.IntegerField()
    duration = serializers.FloatField()
    created_at = serializers.CharField()


class TwitchStreamerContentResponseSerializer(serializers.Serializer):
    streamer = TwitchStreamerDetailSerializer()
    videos = TwitchVideoSerializer(many=True)
    clips = TwitchClipSerializer(many=True)
