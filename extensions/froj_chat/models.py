from django.db import models
from django.conf import settings

User = settings.AUTH_USER_MODEL


class Message(models.Model):
    room = models.CharField(max_length=64)
    author = models.ForeignKey(User, on_delete=models.CASCADE)
    body = models.CharField(max_length=1000)
    sent = models.DateTimeField(auto_now_add=True)
    edited = models.DateTimeField(null=True, blank=True)
    reply = models.ForeignKey('self', null=True, on_delete=models.SET_NULL)
    hidden = models.BooleanField(default=False)

    class Meta:
        indexes = [models.Index(fields=['room', 'id'])]


class Seat(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    room = models.CharField(max_length=64)
    peer = models.ForeignKey(User, null=True, related_name='+', on_delete=models.CASCADE)
    latest = models.BigIntegerField(default=0)
    seen = models.BigIntegerField(default=0)
    joined_after = models.BigIntegerField(default=0, null=True)

    class Meta:
        unique_together = [('user', 'room')]


class Reaction(models.Model):
    message = models.ForeignKey(Message, on_delete=models.CASCADE)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    emoji = models.CharField(max_length=12)

    class Meta:
        unique_together = [('message', 'user')]


class Restriction(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    banned = models.BooleanField(default=False)
    until = models.DateTimeField(null=True)


class Action(models.Model):
    moderator = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    event = models.CharField(max_length=20)
    target = models.BigIntegerField(null=True)
    created = models.DateTimeField(auto_now_add=True)


class GroupRoom(models.Model):
    name = models.CharField(max_length=70)
    owner = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='+')
    created = models.DateTimeField(auto_now_add=True)


class Mention(models.Model):
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name='mentions')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='+')

    class Meta:
        unique_together = [('message', 'user')]


class ArenaPlayer(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='+')
    rating = models.IntegerField(default=1000)
    wins = models.PositiveIntegerField(default=0)
    losses = models.PositiveIntegerField(default=0)
    draws = models.PositiveIntegerField(default=0)


class ArenaDuel(models.Model):
    challenger = models.ForeignKey(User, on_delete=models.CASCADE, related_name='+')
    opponent = models.ForeignKey(User, on_delete=models.CASCADE, related_name='+')
    duration = models.PositiveSmallIntegerField()
    status = models.CharField(max_length=12, default='pending', db_index=True)
    created = models.DateTimeField(auto_now_add=True)
    expires = models.DateTimeField()
    starts = models.DateTimeField(null=True)
    ends = models.DateTimeField(null=True)
    finished = models.DateTimeField(null=True)
    problem_id = models.BigIntegerField(null=True)
    problem_code = models.CharField(max_length=100, blank=True)
    problem_name = models.CharField(max_length=255, blank=True)
    winner = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name='+')
    winning_submission = models.BigIntegerField(null=True)
    reason = models.CharField(max_length=32, blank=True)
    challenger_delta = models.IntegerField(default=0)
    opponent_delta = models.IntegerField(default=0)
    season = models.ForeignKey('ArenaSeason', null=True, on_delete=models.PROTECT, related_name='duels')
    season_challenger_delta = models.IntegerField(null=True)
    season_opponent_delta = models.IntegerField(null=True)

    class Meta:
        indexes = [
            models.Index(fields=['challenger','status']),
            models.Index(fields=['opponent','status']),
        ]


class ArenaSeason(models.Model):
    number = models.PositiveIntegerField(unique=True)
    starts = models.DateTimeField()
    ends = models.DateTimeField()


class ArenaSeasonPlayer(models.Model):
    season = models.ForeignKey(ArenaSeason, on_delete=models.CASCADE)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='+')
    rating = models.IntegerField(default=1000)
    wins = models.PositiveIntegerField(default=0)
    losses = models.PositiveIntegerField(default=0)
    draws = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = [('season', 'user')]
        indexes = [models.Index(fields=['season','rating'])]


class ArenaQueue(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='+')
    season = models.ForeignKey(ArenaSeason, on_delete=models.CASCADE)
    duration = models.PositiveSmallIntegerField()
    joined = models.DateTimeField()
    last_seen = models.DateTimeField()

    class Meta:
        indexes = [models.Index(fields=['season','duration','joined'])]



class DailyChallenge(models.Model):
    day = models.DateField(unique=True)
    problem_id = models.BigIntegerField()
    published = models.DateTimeField()


class DailyCompletion(models.Model):
    challenge = models.ForeignKey(DailyChallenge, on_delete=models.PROTECT)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='+')
    submission_id = models.BigIntegerField()
    submitted = models.DateTimeField()

    class Meta:
        unique_together = [('challenge', 'user')]
        indexes = [models.Index(fields=['user', 'challenge'])]


class AchievementUnlock(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='+')
    key = models.CharField(max_length=40)
    unlocked = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [('user', 'key')]
