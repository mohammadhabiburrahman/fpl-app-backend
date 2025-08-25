from rest_framework import viewsets
from rest_framework.permissions import AllowAny
from .models import Team, Player, SeasonConfig, TransferHistory, Match, Bid
from .serializers import (
    TeamSummarySerializer, PlayerSerializer,
     SeasonConfigSerializer, TransferHistorySerializer,
    MatchSerializer, BidSerializer
)
from django.db.models import Q
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, parser_classes
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework import generics
from rest_framework import permissions
from rest_framework.decorators import action
from django.utils import timezone

@api_view(['GET'])
def get_all_teams_summary(request):
    teams = Team.objects.all()
    serializer = TeamSummarySerializer(teams, many=True, context={'request': request})
    return Response(serializer.data)

@api_view(['GET'])
def team_players(request, team_id):
    try:
        team = Team.objects.get(id=team_id)
    except Team.DoesNotExist:
        return Response({'error': 'Team not found'}, status=404)

    position_order = {'GK': 1, 'DF': 2, 'MF': 3, 'FW': 4}

    players = Player.objects.filter(team=team).order_by(
        *(["position"] if position_order is None else [])
    )

    players = sorted(players, key=lambda p: position_order.get(p.position, 99))

    serializer = PlayerSerializer(players, many=True)
    total_weekly_wage = sum(p.weekly_wage for p in players)
    

    if players:
        main_players_count = sum(
            1 for p in players if not p.is_academy_player
        )

        academy_players_count = sum(
            1 for p in players if p.is_academy_player
        )
    loaned_out_count = Player.objects.filter(loan_from_team=team, is_loan=True, is_academy_player=False).count()
    main_players_count += loaned_out_count

    return Response({
        'team_name': team.name,
        'logo': request.build_absolute_uri(team.logo.url) if team.logo else None,
        'total_weekly_wage': total_weekly_wage,
        'forecast_end_balance': team.forecast_end_balance,
        'current_balance': team.current_balance,
        'total_players': main_players_count,
        'academy_players': academy_players_count,
        'players': serializer.data,
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_my_team(request):
    try:
        team = Team.objects.get(user_name=request.user)
        return Response({
            "username": request.user.username,
            "name": team.name,
            "manager_name": team.manager_name,
            "manager_photo": request.build_absolute_uri(team.manager_photo.url),
            "logo": request.build_absolute_uri(team.logo.url),
            "current_balance": team.current_balance
        })
    except Team.DoesNotExist:
        return Response({"error": "No team found for this user"}, status=404)
    
@api_view(['PUT'])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def update_team_images(request):
    try:
        team = Team.objects.get(user_name=request.user)

        if 'manager_photo' in request.FILES:
            team.manager_photo = request.FILES['manager_photo']

        if 'logo' in request.FILES:
            team.logo = request.FILES['logo']

        team.save()

        return Response({
            "message": "Updated successfully",
            "manager_photo": request.build_absolute_uri(team.manager_photo.url),
            "logo": request.build_absolute_uri(team.logo.url),
        })

    except Team.DoesNotExist:
        return Response({"error": "Team not found"}, status=404)



class SeasonConfigViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = SeasonConfig.objects.all()
    serializer_class = SeasonConfigSerializer

class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = request.user
        old_password = request.data.get('old_password')
        new_password = request.data.get('new_password')

        if not user.check_password(old_password):
            return Response({"detail": "Old password is incorrect."}, status=status.HTTP_400_BAD_REQUEST)

        user.set_password(new_password)
        user.save()

        return Response({"detail": "Password changed successfully."}, status=status.HTTP_200_OK)

@api_view(['GET'])
def player_details(request, player_id):
    try:
        player = Player.objects.get(id=player_id)
    except Player.DoesNotExist:
        return Response({"error": "Player not found"}, status=status.HTTP_404_NOT_FOUND)

    serializer = PlayerSerializer(player)
    return Response(serializer.data)


class TeamTransferHistoryAPIView(generics.ListAPIView):
    serializer_class = TransferHistorySerializer

    def get_queryset(self):
        team_id = self.kwargs.get('team_id')
        return TransferHistory.objects.filter(
            Q(from_team_id=team_id) | Q(to_team_id=team_id)
        ).order_by('-id')
    
class PlayerTransferHistoryAPIView(generics.ListAPIView):
    serializer_class = TransferHistorySerializer

    def get_queryset(self):
        player_id = self.kwargs['player_id']
        return TransferHistory.objects.filter(player_id=player_id).select_related("from_team", "to_team", "player", "season")

    

def get_serializer_context(self):
    context = super().get_serializer_context()
    context['team_id'] = self.kwargs.get('team_id')
    return context


# 1️⃣ Team-wise matches (all seasons)
@api_view(['GET'])
def team_matches(request, team_id):
    try:
        team = Team.objects.get(id=team_id)
    except Team.DoesNotExist:
        return Response({"error": "Team not found"}, status=status.HTTP_404_NOT_FOUND)

    matches = Match.objects.filter(
        home_team=team
    ) | Match.objects.filter(
        away_team=team
    )

    matches = matches.order_by("-id")
    serializer = MatchSerializer(matches, many=True)
    return Response(serializer.data)


# 2️⃣ Active season matches only
@api_view(['GET'])
def active_season_matches(request):
    active_season = SeasonConfig.get_active_season()
    if not active_season:
        return Response({"error": "No active season found"}, status=status.HTTP_404_NOT_FOUND)

    matches = Match.objects.filter(round__season=active_season).order_by("round__round_number")
    serializer = MatchSerializer(matches, many=True)
    return Response(serializer.data)

@api_view(["GET"])
def players_list(request):
    players = Player.objects.all().order_by("last_name")
    serializer = PlayerSerializer(players, many=True)
    return Response(serializer.data)

class BidViewSet(viewsets.ModelViewSet):
    queryset = Bid.objects.all()
    serializer_class = BidSerializer
    permission_classes = [permissions.IsAuthenticated]

    def perform_create(self, serializer):
        serializer.save(bidder=self.request.user)

    @action(detail=False, methods=["get"])
    def active_bids(self, request):
        # show all ongoing bids (not expired)
        bids = Bid.objects.filter(expiry_time__gt=timezone.now())
        serializer = self.get_serializer(bids, many=True)
        return Response(serializer.data)
