"""
Football Simulation Engine - Refactored
Simulation de matchs de football américain avec système de notation des joueurs
"""

import random
import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional


# ========================================
# CONFIGURATION & CONSTANTES
# ========================================

class Config:
    """Configuration centralisée pour le simulateur"""
    
    # Chemins des fichiers
    ROSTER_PATH = r"c:/Users/adrie/OneDrive/Bureau/draft/Rosters/full_roster.csv"
    PLAYERS_PATH = r"c:/Users/adrie/OneDrive/Bureau/draft/Players/all_players_ratings.csv"
    
    # Configurations de personnel
    PERSONNEL_CONFIGS = {
        11: {"QB": 1, "RB": 1, "WR": 3, "TE": 1, "OL": 5, "DL": 4, "LB": 2, "CB": 3, "S": 2, "K": 1, "P": 1},
        10: {"QB": 1, "RB": 1, "WR": 4, "TE": 0, "OL": 5, "DL": 4, "LB": 1, "CB": 3, "S": 3, "K": 1, "P": 1},
        12: {"QB": 1, "RB": 1, "WR": 2, "TE": 2, "OL": 5, "DL": 4, "LB": 3, "CB": 2, "S": 2, "K": 1, "P": 1},
        22: {"QB": 1, "RB": 2, "WR": 1, "TE": 2, "OL": 5, "DL": 4, "LB": 4, "CB": 1, "S": 2, "K": 1, "P": 1}
    }
    
    # Pondérations pour le calcul de grade
    OFFENSE_WEIGHTS = {
        "QB": {"pass": 0.70, "run": 0.10},
        "RB": {"pass": 0.10, "run": 0.60},
        "WR": {"pass": 0.40, "run": 0.10},
        "TE": {"pass": 0.25, "run": 0.20},
        "OL": {"pass": 0.30, "run": 0.40},
    }
    
    DEFENSE_WEIGHTS = {
        "DL": {"pass": 0.40, "run": 0.30},
        "EDGE": {"pass": 0.50, "run": 0.30},
        "LB": {"pass": 0.30, "run": 0.40},
        "CB": {"pass": 0.50, "run": 0.20},
        "S": {"pass": 0.45, "run": 0.25},
    }
    
    # Colonnes de stats par type de jeu
    OFFENSE_STATS = {
        "pass": ["accuracy", "arm_talent", "route running", "catching", 
                 "pass_block_footwork", "pass_block_strenght"],
        "run": ["speed", "strength", "trucking", "vision", 
                "run_block_footwork", "run_block_strength"]
    }
    
    DEFENSE_STATS = {
        "pass": ["man_coverage", "zone_coverage", "pass_rush_technique", 
                 "pass_rush_strength", "tackle"],
        "run": ["block_shedding", "tackle", "strength", "run_block_strength"]
    }
    
    # Positions par unité
    OFFENSIVE_POSITIONS = ["QB", "RB", "WR", "TE", "OL"]
    DEFENSIVE_POSITIONS = ["DL", "LB", "CB", "S"]
    SPECIAL_TEAMS_POSITIONS = ["K", "P"]


# ========================================
# UTILITAIRES
# ========================================

class DataLoader:
    """Gestion du chargement des données"""
    
    _roster_cache = None
    _players_cache = None
    
    @classmethod
    def load_roster(cls) -> pd.DataFrame:
        """Charge le roster avec mise en cache"""
        if cls._roster_cache is None:
            cls._roster_cache = pd.read_csv(Config.ROSTER_PATH)
        return cls._roster_cache
    
    @classmethod
    def load_players(cls) -> pd.DataFrame:
        """Charge les données des joueurs avec mise en cache"""
        if cls._players_cache is None:
            cls._players_cache = pd.read_csv(Config.PLAYERS_PATH)
        return cls._players_cache
    
    @classmethod
    def clear_cache(cls):
        """Vide le cache des données"""
        cls._roster_cache = None
        cls._players_cache = None


# ========================================
# SYSTÈME DE NOTATION DES ÉQUIPES
# ========================================

class TeamGrader:
    """Calcul des notes d'équipe basées sur les joueurs"""
    
    @staticmethod
    def get_on_field_players(team: str, offense: bool = True, personnel: int = 11) -> List[str]:
        """
        Récupère les meilleurs joueurs sur le terrain pour une équipe
        
        Args:
            team: Nom de l'équipe
            offense: True pour attaque, False pour défense
            personnel: Configuration de personnel (11, 10, 12, 22)
        
        Returns:
            Liste des noms des joueurs sélectionnés
        """
        ratings = DataLoader.load_roster()
        team_players = ratings[ratings["Team"] == team].sort_values('grade', ascending=False)
        
        positions_needed = Config.PERSONNEL_CONFIGS.get(personnel, Config.PERSONNEL_CONFIGS[11])
        selected_players = []
        
        positions = Config.OFFENSIVE_POSITIONS if offense else Config.DEFENSIVE_POSITIONS
        
        for position in positions:
            players_at_position = team_players[team_players["position"] == position]
            count = positions_needed.get(position, 0)
            if count > 0:
                selected = players_at_position.nlargest(count, 'grade')
                selected_players.extend(selected['name'].tolist())
        
        return selected_players
    
    @staticmethod
    def get_team_grade(selected_players: List[str], offense: bool = True, 
                       play_type: str = "pass") -> Tuple[float, Dict]:
        """
        Calcule le grade d'une équipe pour un type de jeu
        
        Args:
            selected_players: Liste des noms des joueurs
            offense: True pour attaque, False pour défense
            play_type: 'pass' ou 'run'
        
        Returns:
            Tuple (score_total, détails_par_joueur)
        """
        play_type = play_type.lower()
        if play_type not in ["pass", "run"]:
            raise ValueError("play_type doit être 'pass' ou 'run'")
        
        ratings = DataLoader.load_roster()
        
        # Sélection des colonnes et pondérations
        if offense:
            stats_cols = Config.OFFENSE_STATS[play_type]
            weights = Config.OFFENSE_WEIGHTS
        else:
            stats_cols = Config.DEFENSE_STATS[play_type]
            weights = Config.DEFENSE_WEIGHTS
        
        team_score = 0
        details = {}
        
        for name in selected_players:
            row = ratings[ratings["name"] == name]
            if row.empty:
                print(f"⚠️ Joueur introuvable : {name}")
                continue
            
            row = row.iloc[0]
            pos = row["position"]
            
            # Calcul du score de base
            stats = row[stats_cols].fillna(0)
            base_score = stats.mean()
            
            # Application de la pondération
            default_weight = {"pass": 0.10, "run": 0.10}
            weight = weights.get(pos, default_weight)[play_type]
            player_score = base_score * weight
            
            team_score += player_score
            details[name] = {
                "position": pos,
                "base_score": float(base_score),
                "weight": float(weight),
                "final_score": float(player_score)
            }
        
        return team_score, details


# ========================================
# CLASSES PRINCIPALES
# ========================================

class Team:
    """Représente une équipe de football"""
    
    def __init__(self, name: str, roster: Optional[List[str]] = None):
        self.name = name
        self.score = 0
        self.roster = roster if roster is not None else []
        
        # Calcul des grades moyens
        if roster is not None:
            self._calculate_unit_grades()
        else:
            self.offense = 50
            self.defense = 50
            self.special_teams = 50
    
    def _calculate_unit_grades(self):
        """Calcule les grades moyens par unité"""
        ratings = DataLoader.load_players()
        team_players = ratings[ratings["name"].isin(self.roster)]
        
        # Attaque
        offense_players = team_players[team_players["position"].isin(Config.OFFENSIVE_POSITIONS)]
        self.offense = offense_players["grade"].mean() if not offense_players.empty else 50
        
        # Défense
        defense_players = team_players[team_players["position"].isin(Config.DEFENSIVE_POSITIONS)]
        self.defense = defense_players["grade"].mean() if not defense_players.empty else 50
        
        # Équipes spéciales
        st_players = team_players[team_players["position"].isin(Config.SPECIAL_TEAMS_POSITIONS)]
        self.special_teams = st_players["grade"].mean() if not st_players.empty else 50
        
        # Gestion des NaN
        self.offense = self.offense if not np.isnan(self.offense) else 50
        self.defense = self.defense if not np.isnan(self.defense) else 50
        self.special_teams = self.special_teams if not np.isnan(self.special_teams) else 50


class MatchEngine:
    """Moteur de simulation de match"""
    
    def __init__(self, team1: Team, team2: Team, is_playoff: bool = False, personnel: int = 11):
        self.team1 = team1
        self.team2 = team2
        self.is_playoff = is_playoff
        self.personnel = personnel  # Configuration de personnel par défaut
        
        # État du jeu
        self.possession = team1
        self.down = 1
        self.distance = 10
        self.yardline = 25
        
        # Temps
        self.current_quarter = 1
        self.time_remaining = 900  # 15 minutes par quart
        self.game_clock = 3600  # 60 minutes total
        
        # Log des jeux
        self.play_log = []
    
    # ========================================
    # GESTION DU TEMPS
    # ========================================
    
    @staticmethod
    def format_time(seconds: int) -> str:
        """Convertit les secondes en format MM:SS"""
        minutes = seconds // 60
        secs = seconds % 60
        return f"{minutes:02d}:{secs:02d}"
    
    def advance_clock(self, play_type: str, result: str) -> int:
        """Calcule et applique le temps écoulé pour un jeu"""
        if play_type in ['kick', 'punt']:
            time_elapsed = random.randint(5, 10)
        elif play_type == 'run':
            time_elapsed = random.randint(30, 50)
        elif 'Incomplete' in result:
            time_elapsed = random.randint(5, 10)
        else:
            time_elapsed = random.randint(35, 55)
        
        self.time_remaining -= time_elapsed
        self.game_clock -= time_elapsed
        return time_elapsed
    
    def check_quarter_end(self) -> bool:
        """Vérifie si le quart est terminé"""
        if self.time_remaining <= 0:
            self.current_quarter += 1
            self.time_remaining = 900
            return True
        return False
    
    # ========================================
    # LOGIQUE DE JEU
    # ========================================
    
    def change_possession(self):
        """Change la possession du ballon"""
        self.possession = self.team1 if self.possession == self.team2 else self.team2
    
    def reset_position(self, yardline: int = 25):
        """Réinitialise la position après un score ou changement de possession"""
        self.down = 1
        self.distance = 10
        self.yardline = yardline
    
    def get_play_type(self) -> str:
        """Détermine le type de jeu à exécuter"""
        if self.down == 4:
            if self.distance > 2:
                return 'kick' if self.yardline >= 55 else 'punt'
            else:
                return random.choices(['run', 'pass'], weights=[0.6, 0.4])[0]
        else:
            # NFL moderne : 60% passes, 40% courses
            return random.choices(['run', 'pass'], weights=[0.4, 0.6])[0]
    
    def get_personnel_for_situation(self) -> int:
        """
        Détermine le personnel à utiliser selon la situation
        
        Returns:
            Configuration de personnel (11, 10, 12, 22)
        """
        # 11 personnel par défaut (standard)
        if self.distance >= 10:
            # Longue distance : plus de receveurs (10 personnel)
            return random.choices([10, 11], weights=[0.3, 0.7])[0]
        elif self.distance <= 3:
            # Courte distance : plus de puissance (12 ou 22 personnel)
            return random.choices([11, 12, 22], weights=[0.5, 0.3, 0.2])[0]
        else:
            # Distance moyenne : principalement 11, parfois 12
            return random.choices([11, 12], weights=[0.8, 0.2])[0]
    
    def calculate_offense_advantage(self, play_type: str, personnel: int = 11) -> float:
        """
        Calcule l'avantage offensif basé sur les joueurs sur le terrain
        
        Args:
            play_type: 'pass' ou 'run'
            personnel: Configuration de personnel (11, 10, 12, 22)
        
        Returns:
            Avantage offensif (positif = avantage attaque)
        """
        offense = self.possession
        defense = self.team1 if self.possession == self.team2 else self.team2
        
        # Récupération des joueurs sur le terrain
        off_players = TeamGrader.get_on_field_players(offense.name, offense=True, personnel=personnel)
        def_players = TeamGrader.get_on_field_players(defense.name, offense=False, personnel=personnel)
        
        # Calcul des grades spécifiques au type de jeu
        off_grade, _ = TeamGrader.get_team_grade(off_players, offense=True, play_type=play_type)
        def_grade, _ = TeamGrader.get_team_grade(def_players, offense=False, play_type=play_type)
        
        # Normalisation : les grades sont déjà pondérés, on les ramène à une échelle comparable
        # Typiquement les grades pondérés sont entre 0 et ~40, on les normalise
        off_grade = off_grade if not np.isnan(off_grade) else 5
        def_grade = def_grade if not np.isnan(def_grade) else 5
        
        # Équilibre: La défense compte 68% + bonus offense (+1.5)
        return (off_grade - (def_grade * 0.68)) / 2 + 1.5
    
    # ========================================
    # SIMULATION DES JEUX
    # ========================================
    
    def simulate_run_play(self, off_advantage: float) -> Tuple[int, str]:
        """Simule un jeu de course"""
        base_yards = 4.8 + off_advantage * 0.65  # Augmenté de 4.7 à 4.8
        yards_gained = int(random.gauss(base_yards, 3.3))  # Variance augmentée de 3.2 à 3.3
        yards_gained = max(-2, yards_gained)
        return yards_gained, 'Run'
    
    def simulate_pass_play(self, off_advantage: float) -> Tuple[int, str]:
        """Simule un jeu de passe"""
        completion_rate = 0.60 + (off_advantage * 0.02)
        completion_rate = max(0.45, min(0.80, completion_rate))
        
        if random.random() < completion_rate:
            base_yards = 7.5 + off_advantage * 0.6
            yards_gained = int(random.gauss(base_yards, 5))
            yards_gained = max(0, yards_gained)
            
            # Grosse action (15% de chance)
            if random.random() < 0.15:
                yards_gained += random.randint(15, 40)
                return yards_gained, 'Pass Complete (Big Play)'
            else:
                return yards_gained, 'Pass Complete'
        else:
            return 0, 'Pass Incomplete'
    
    def simulate_field_goal(self) -> Tuple[str, int]:
        """Simule un field goal"""
        ratings = DataLoader.load_players()
        offense = self.possession
        
        team_kickers = ratings[(ratings["name"].isin(offense.roster)) & 
                               (ratings["position"] == "K")]
        
        if not team_kickers.empty:
            kick_accuracy = team_kickers["kick_accuracy"].mean()
            kick_power = team_kickers["kick_power"].mean()
            success_prob = (kick_accuracy * 0.7 + kick_power * 0.3) / 100
        else:
            success_prob = offense.special_teams / 100
        
        # Ajustement selon la distance
        distance_to_goal = 100 - self.yardline
        kick_distance = distance_to_goal + 17
        
        if kick_distance < 40:
            success_prob = min(0.90, success_prob * 1.2)
        elif kick_distance > 50:
            success_prob = success_prob * 0.7
        
        if random.random() < success_prob:
            return 'Field Goal Good', 3
        else:
            return 'Field Goal Missed', 0
    
    def simulate_punt(self) -> Tuple[str, int]:
        """Simule un punt"""
        ratings = DataLoader.load_players()
        offense = self.possession
        
        team_punters = ratings[(ratings["name"].isin(offense.roster)) & 
                               (ratings["position"] == "P")]
        
        if not team_punters.empty:
            punt_power = team_punters["kick_power"].mean()
            punt_accuracy = team_punters["kick_accuracy"].mean()
        else:
            punt_power = punt_accuracy = offense.special_teams
        
        mean_distance = punt_power
        actual_distance = int(random.gauss(mean_distance, max(1, (100 - punt_accuracy) / 5)))
        landing_yardline = self.yardline + actual_distance
        
        if landing_yardline > 100:
            return 'Punt Touchback', 20
        else:
            return f'Punt landed at {landing_yardline}', 100 - landing_yardline
    
    def simulate_play(self):
        """Simule un jeu complet"""
        play_id = len(self.play_log) + 1
        start_field_position = self.yardline
        offense = self.possession
        defense = self.team1 if self.possession == self.team2 else self.team2
        quarter = self.current_quarter
        time_before_play = self.time_remaining
        
        play_type = self.get_play_type()
        
        # Détermination du personnel selon la situation
        personnel = self.get_personnel_for_situation()
        
        yards_gained = 0
        result = ''
        
        # Exécution selon le type de jeu
        if play_type == 'run':
            off_advantage = self.calculate_offense_advantage('run', personnel)
            yards_gained, result = self.simulate_run_play(off_advantage)
        
        elif play_type == 'pass':
            off_advantage = self.calculate_offense_advantage('pass', personnel)
            yards_gained, result = self.simulate_pass_play(off_advantage)
        
        elif play_type == 'kick':
            result, points = self.simulate_field_goal()
            offense.score += points
            time_elapsed = self.advance_clock(play_type, result)
            self.change_possession()
            self.reset_position()
            self._log_play(play_id, quarter, time_before_play, time_elapsed, 
                          play_type, result, offense.name, start_field_position, yards_gained, personnel)
            return
        
        elif play_type == 'punt':
            result, new_yardline = self.simulate_punt()
            time_elapsed = self.advance_clock(play_type, result)
            self.change_possession()
            self.reset_position(new_yardline)
            self._log_play(play_id, quarter, time_before_play, time_elapsed, 
                          play_type, result, offense.name, start_field_position, yards_gained, personnel)
            return
        
        # Mise à jour de la position
        self.yardline += yards_gained
        self.distance -= yards_gained
        time_elapsed = self.advance_clock(play_type, result)
        
        # Vérification des scores et situations
        self._check_scoring_situations(offense, defense, result)
        
        # Log du jeu
        self._log_play(play_id, quarter, time_before_play, time_elapsed, 
                      play_type, result, offense.name, start_field_position, yards_gained, personnel)
    
    def _check_scoring_situations(self, offense: Team, defense: Team, result: str):
        """Vérifie et applique les situations de score"""
        if self.yardline >= 100:
            offense.score += 7  # TD + PAT
            self.change_possession()
            self.reset_position()
        
        elif self.yardline < 0:
            defense.score += 2  # Safety
            self.change_possession()
            self.reset_position()
        
        elif self.distance <= 0:
            self.down = 1
            self.distance = 10
        
        else:
            self.down += 1
            if self.down > 4:
                self.change_possession()
                self.yardline = 100 - self.yardline
                self.reset_position(self.yardline)
    
    def _log_play(self, play_id: int, quarter: int, time_before: int, time_elapsed: int,
                  play_type: str, result: str, offense_name: str, 
                  start_pos: int, yards_gained: int, personnel: int):
        """Enregistre un jeu dans le log"""
        self.play_log.append({
            'play_id': play_id,
            'quarter': quarter,
            'time': self.format_time(time_before),
            'time_elapsed': time_elapsed,
            'play_type': play_type,
            'result': result,
            'offense': offense_name,
            'down': self.down,
            'distance': self.distance,
            'start_field_position': start_pos,
            'end_field_position': self.yardline,
            'score': {self.team1.name: self.team1.score, self.team2.name: self.team2.score},
            'yards_gained': yards_gained,
            'personnel': personnel
        })
    
    # ========================================
    # DÉROULEMENT DU MATCH
    # ========================================
    
    def play_quarter(self):
        """Joue un quart-temps complet"""
        while self.time_remaining > 0:
            self.simulate_play()
    
    def play_overtime(self):
        """Joue les prolongations"""
        self.current_quarter = 5
        self.time_remaining = 900
        
        if self.is_playoff:
            # Playoffs : mort subite
            while self.team1.score == self.team2.score:
                self.simulate_play()
                if self.time_remaining <= 0:
                    self.current_quarter += 1
                    self.time_remaining = 900
        else:
            # Saison régulière : un quart-temps
            while self.time_remaining > 0 and self.team1.score == self.team2.score:
                self.simulate_play()
    
    def play_game(self) -> Dict:
        """Joue un match complet"""
        # 4 quart-temps
        for quarter in range(1, 5):
            self.current_quarter = quarter
            self.time_remaining = 900
            self.play_quarter()
        
        # Prolongations si nécessaire
        if self.team1.score == self.team2.score:
            self.play_overtime()
        
        return self.get_result()
    
    def get_result(self) -> Dict:
        """Retourne le résultat du match"""
        winner = (self.team1.name if self.team1.score > self.team2.score 
                 else self.team2.name if self.team2.score > self.team1.score 
                 else "Tie")
        
        return {
            "Home": self.team1.score,
            "Away": self.team2.score,
            "winner": winner,
            "overtime": self.current_quarter > 4,
            "final_quarter": self.current_quarter,
            "play_log": self.play_log
        }


# ========================================
# FONCTIONS PRINCIPALES
# ========================================

def main(team1_name: str, team2_name: str, year: str, game_id: str, 
         is_playoff: bool = False) -> Dict:
    """
    Fonction principale pour simuler un match (compatible avec l'ancien code)
    
    Args:
        team1_name: Nom de l'équipe domicile
        team2_name: Nom de l'équipe extérieure
        year: Année de la saison
        game_id: Identifiant du match
        is_playoff: True si match de playoffs
    
    Returns:
        Dictionnaire avec les résultats du match
    """
    return simulate_match(team1_name, team2_name, year, game_id, is_playoff)


def simulate_match(team1_name: str, team2_name: str, year: str, game_id: str, 
                   is_playoff: bool = False) -> Dict:
    """
    Simule un match entre deux équipes
    
    Args:
        team1_name: Nom de l'équipe domicile
        team2_name: Nom de l'équipe extérieure
        year: Année de la saison
        game_id: Identifiant du match
        is_playoff: True si match de playoffs
    
    Returns:
        Dictionnaire avec les résultats du match
    """
    # Chargement des rosters
    team_roster = pd.read_csv("Rosters/full_roster.csv")
    team1_roster = team_roster[team_roster['Team'] == team1_name]['name'].tolist()
    team2_roster = team_roster[team_roster['Team'] == team2_name]['name'].tolist()
    
    # Création des équipes
    team_a = Team(team1_name, roster=team1_roster)
    team_b = Team(team2_name, roster=team2_roster)
    
    # Simulation du match
    engine = MatchEngine(team_a, team_b, is_playoff=is_playoff)
    result = engine.play_game()
    
    # Sauvegarde des logs
    play_log_df = pd.DataFrame(result['play_log'])
    play_log_df.to_csv('MatchEngine/play_log.csv', index=False)
    play_log_df.to_csv(f'Games/{year}/GameLogs/{game_id}_play_log.csv', index=False)
    
    return result


# ========================================
# EXEMPLES D'UTILISATION
# ========================================

if __name__ == "__main__":
    # Exemple 1 : Calcul de grade d'équipe
    print("=== Calcul des grades d'équipe ===")
    
    # Patriots - Attaque
    patriots_offense = TeamGrader.get_on_field_players("Patriots", offense=True, personnel=11)
    pass_grade, _ = TeamGrader.get_team_grade(patriots_offense, offense=True, play_type="pass")
    run_grade, _ = TeamGrader.get_team_grade(patriots_offense, offense=True, play_type="run")
    
    print(f"Patriots Offense - Pass Grade: {pass_grade:.2f}")
    print(f"Patriots Offense - Run Grade: {run_grade:.2f}")
    
    # Chiefs - Défense
    chiefs_defense = TeamGrader.get_on_field_players("Chiefs", offense=False, personnel=11)
    def_pass_grade, _ = TeamGrader.get_team_grade(chiefs_defense, offense=False, play_type="pass")
    def_run_grade, _ = TeamGrader.get_team_grade(chiefs_defense, offense=False, play_type="run")
    
    print(f"Chiefs Defense - Pass Grade: {def_pass_grade:.2f}")
    print(f"Chiefs Defense - Run Grade: {def_run_grade:.2f}")
    
    # Exemple 2 : Simulation de match avec la fonction main()
    print("\n=== Simulation de match ===")
    print("Utilisation: match_engine.main(row['Home'], row['Away'], year, row['GameId'])")
    # result = main("Patriots", "Chiefs", "2024", "game_001", is_playoff=False)
    # print(f"Score final: {result['Home']} - {result['Away']}")
    # print(f"Vainqueur: {result['winner']}")
    # print(f"Prolongations: {'Oui' if result['overtime'] else 'Non'}")