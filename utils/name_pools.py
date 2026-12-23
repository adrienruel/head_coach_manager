"""
Bassins de noms par origine pour les joueurs, coachs et GM (tous masculins), avec le poids de chaque origine.
Un nom est tiré en deux temps : l'origine (selon son poids), puis un prénom et un nom de cette origine ; un prénom anglo-américain
accompagne parfois un nom d'une autre origine (comme dans la vraie vie : Marcus Tuiasosopo, Daniel Okafor...).
`python -m utils.name_pools` régénère utils/firstnames.csv et utils/surnames.csv (listes plates où la fréquence d'un nom reflète son poids),
lues par les coachs et les GM.
"""
import os
import random

_DIR = os.path.dirname(os.path.abspath(__file__))


def _words(text):
    return text.split()


POOLS = {
    "anglo": {
        "weight": 20,
        "first": _words("""James John Robert Michael William David Richard Joseph Thomas Charles Christopher Daniel Matthew Anthony Mark Donald Steven Paul Andrew
            Joshua Kenneth Kevin Brian George Timothy Ronald Edward Jason Jeffrey Ryan Jacob Gary Nicholas Eric Jonathan Stephen Larry Justin Scott Brandon
            Benjamin Samuel Gregory Alexander Frank Patrick Raymond Jack Dennis Jerry Tyler Aaron Jose Adam Nathan Henry Douglas Zachary Peter Kyle Walter
            Ethan Jeremy Harold Keith Christian Roger Noah Gerald Carl Terry Sean Austin Arthur Lawrence Jesse Dylan Bryan Joe Jordan Billy Bruce Albert
            Willie Gabriel Logan Alan Juan Wayne Roy Ralph Randy Eugene Vincent Russell Elijah Louis Bobby Philip Johnny Bradley Cody Colton Hunter Garrett
            Trevor Grant Chase Blake Cole Mason Landon Carter Brady Drew Wyatt Dalton Tanner Jared Derek Shane Cameron Travis Spencer Seth Caleb Luke Owen
            Levi Evan Connor Cooper Hayden Parker Preston Riley Dustin Clayton Colby Trent Wesley Rhett Bryce Jaxon Easton Brock Beau Tucker Griffin"""),
        "last": _words("""Smith Johnson Williams Brown Jones Miller Davis Wilson Anderson Taylor Thomas Moore Martin Jackson Thompson White Harris Clark Lewis Robinson
            Walker Young Allen King Wright Scott Hill Green Adams Baker Nelson Carter Mitchell Roberts Turner Phillips Campbell Parker Evans Edwards Collins
            Stewart Morris Rogers Reed Cook Morgan Bell Murphy Bailey Cooper Richardson Cox Howard Ward Peterson Gray James Watson Brooks Kelly Sanders Price
            Bennett Wood Barnes Ross Henderson Coleman Jenkins Perry Powell Long Patterson Hughes Flores Butler Simmons Foster Bryant Alexander Russell
            Griffin Hayes Myers Ford Hamilton Graham Sullivan Wallace West Cole Hunt Gibson Ellis Stevens Tucker Porter Hunter Hicks Crawford Henry Boyd
            Mason Kennedy Warren Dixon Burns Gordon Shaw Holmes Rice Robertson Hunt Black Daniels Palmer Mills Nichols Grant Knight Ferguson Stone Hawkins
            Dunn Perkins Hudson Spencer Gardner Stephens Payne Pierce Berry Matthews Arnold Wagner Willis Ray Watkins Olson Carroll Duncan Snyder Hart
            Cunningham Bradley Lane Andrews Ruiz Harper Fox Riley Armstrong Carpenter Weaver Greene Lawrence Elliott Chavez Sims Austin Peters Kelley
            Franklin Lawson Fields Ryan Schmidt Carr Castillo Wheeler Chapman Oliver Montgomery Richards Williamson Johnston Banks Meyer Bishop McCoy Howell
            Morrison Hansen Harvey Little Burton Stanley Nguyen George Jacobs Reid Kim Fuller Lynch Dean Gilbert Garrett Romero Welch Larson Frazier Burke
            Hanson Day Mendoza Moreno Bowman Medina Fowler Brewer Hoffman Carlson Silva Pearson Holland Douglas Fleming Jensen Vargas Byrd Davidson Hopkins
            May Terry Herrera Wade Soto Walters Curtis Neal Caldwell Lowe Jennings Barnett Graves Jimenez Horton Shelton Barrett Obrien Castro Sutton
            Gregory McKinney Lucas Miles Craig Rodriquez Chambers Holt Lambert Fletcher Watts Bates Hale Rhodes Pena Beck Newman Haynes McDaniel Mendez
            Bush Vaughn Parks Dawson Santiago Norris Hardy Love Steele Curry Powers Schultz Barker Guzman Page Munoz Ball Keller Chandler Weber Leonard
            Walsh Lyons Ramsey Wolfe Schneider Mullins Benson Sharp Bowen Daniel Barber Cummings Hines Baldwin Griffith Valdez Hubbard Salazar Reeves
            Warner Stevenson Burgess Santos Tate Cross Garner Mann Mack Moss Thornton Dennis McGee Farmer Delgado Aguilar Vega Glover Manning Cohen
            Harmon Rodgers Robbins Newton Todd Blair Higgins Ingram Reese Cannon Strickland Townsend Potter Goodwin Walton Rowe Hampton Ortega Patton
            Swanson Joseph Francis Goodman Maldonado Yates Becker Erickson Hodges Rios Conner Adkins Webster Norman Malone Hammond Flowers Cobb Moody
            Quinn Blake Maxwell Pope Floyd Osborne Paul McCarthy Guerrero Lindsey Estrada Sandoval Gibbs Tyler Gross Fitzgerald Stokes Doyle Sherman
            Saunders Wise Colon Gill Alvarado Greer Padilla Simon Waters Nunez Ballard Schwartz McBride Houston Christensen Klein Pratt Briggs Parsons
            McLaughlin Zimmerman French Buchanan Moran Copeland Roy Pittman Brady McCormick Holloway Brock Poole Frank Logan Owen Bass Marsh Drake Wong
            Jefferson Park Morton Abbott Sparks Patrick Norton Huff Clayton Massey Lloyd Figueroa Carson Bowers Roberson Barton Tran Lamb Harrington
            Casey Boone Cortez Clarke Mathis Singleton Wilkins Cain Bryan Underwood Hogan McKenzie Collier Luna Phelps McGuire Allison Bridges Wilkerson
            Nash Summers Atkins"""),
    },
    "irish_scots": {
        "weight": 3,
        "first": _words("""Sean Patrick Liam Connor Colin Declan Brendan Kieran Ryan Callum Duncan Angus Ewan Fraser Hamish Malcolm Gavin Rory Finn Cian Eamon Desmond
            Niall Aidan Cormac Donovan Dermot Kevin Brian Ronan Seamus Tadhg Fergus Ian Alistair Craig Kyle"""),
        "last": _words("""Murphy Kelly Sullivan Walsh Obrien Byrne Ryan Doyle McCarthy Gallagher Doherty Kennedy Lynch Murray Quinn Moore McLaughlin Carroll Connolly
            Daly Connell Dunne Brennan Burke Collins Campbell Clarke Johnston Hughes Flanagan Fitzpatrick Maguire Brady Boyle Hayes Healy Keane Nolan Kavanagh
            Donnelly Riordan Cassidy Reilly Duffy Farrell Casey Mahoney Callahan Sheridan Hogan McBride McDonald McGregor MacLeod Fraser Cameron Stewart
            Buchanan Henderson Munro Sinclair Gordon Graham Kerr Lindsay Ramsay Wallace Crawford Douglas Hamilton Murdoch Galloway Dunbar Forbes"""),
    },
    "german_dutch": {
        "weight": 4,
        "first": _words("""Lukas Jonas Matthias Stefan Klaus Dieter Hans Karl Friedrich Wilhelm Otto Felix Max Moritz Leon Tobias Sebastian Florian Fabian Kurt Rolf
            Dirk Jan Pieter Willem Hendrik Maarten Joost Bram Wout Sander Henk Erik Axel Gunnar"""),
        "last": _words("""Mueller Schmidt Schneider Fischer Weber Meyer Wagner Becker Schulz Hoffmann Koch Richter Klein Wolf Schroeder Neumann Schwarz Zimmermann Braun
            Krueger Hofmann Hartmann Lange Schmitt Werner Krause Meier Lehmann Schmid Schulze Maier Koehler Herrmann Koenig Walter Mayer Huber Kaiser Fuchs
            Peters Lang Scholz Moeller Weiss Jung Hahn Schubert Vogel Friedrich Keller Guenther Frank Berger Winkler Roth Beck Lorenz Baumann Franke Albrecht
            Schuster Simon Ludwig Boehm Winter Kraus Martin Schumacher Kraemer Vogt Stein Jaeger Otto Sommer Gross Seidel Heinrich Brandt Haas Schreiber
            Graf Schulte Dietrich Ziegler Kuhn Kuehn Pohl Engel Horn Busch Bergmann Thomas Voigt Sauer Arnold Wolff Pfeiffer VanDijk DeJong Bakker Visser
            Smit Meijer Bos Vos Peeters Hendriks Dekker Brouwer VanDerBerg"""),
    },
    "italian": {
        "weight": 3,
        "first": _words("""Anthony Vincent Salvatore Dominic Nicholas Marco Luca Matteo Giovanni Antonio Paolo Carmine Angelo Rocco Santo Tony Frankie Joey Dino Enzo Lorenzo
            Fabio Roberto Stefano Gino Sal Carlo Mario Nico Leo"""),
        "last": _words("""Rossi Russo Ferrari Esposito Bianchi Romano Colombo Ricci Marino Greco Bruno Gallo Conti DeLuca Mancini Costa Giordano Rizzo Lombardi Moretti
            Barbieri Fontana Santoro Mariani Rinaldi Caruso Ferrara Galli Martini Leone Longo Gentile Martinelli Vitale Lombardo Serra Coppola Santoro
            DeSantis DAngelo Marchetti Parisi Villa Conte Ferraro Ferri Fabbri Bianco Marini Grasso Valentini Messina Sala DeAngelis Gatti Pellegrini
            Palumbo Sanna Farina Rizzi Monti Cattaneo Morelli Amato Silvestri Mazza Testa Grassi Pellegrino Carbone Giuliani Benedetti Barone Rossetti
            Caputo Montanari Guerra Palmieri Bernardi Martino Fiore DeRosa Maggio Orlando Damico Basile Neri Rizzuto Scarpa Bellini Corso Abruzzo"""),
    },
    "slavic": {
        "weight": 3,
        "first": _words("""Alexander Mikhail Dmitri Ivan Nikolai Sergei Viktor Andrei Pavel Tomas Jakub Marek Piotr Krzysztof Tomasz Marcin Lukasz Bogdan Stanislav Vlad
            Dragan Milan Goran Nenad Luka Ante Marko Josip Zoran Branko Igor Oleg Yuri Boris Wojciech Kamil Dawid"""),
        "last": _words("""Kowalski Nowak Wisniewski Wojcik Kowalczyk Kaminski Lewandowski Zielinski Szymanski Wozniak Dabrowski Kozlowski Jankowski Mazur Kwiatkowski
            Krawczyk Piotrowski Grabowski Pawlowski Michalski Adamczyk Dudek Zajac Wieczorek Jablonski Majewski Olszewski Jaworski Malinowski Stepien
            Sikora Baran Ivanov Petrov Smirnov Kuznetsov Popov Volkov Sokolov Lebedev Novak Horvat Kovacevic Babic Maric Juric Tomic Peric Markovic Jovanovic
            Petrovic Nikolic Radic Vukovic Simic Stojanovic Ilic Kovalenko Bondarenko Shevchenko Melnyk Tkachenko Kravchenko Novotny Dvorak Cerny
            Prochazka Kral Svoboda Vesely Pospisil Hajek Kolar Sedlak Blaha Matous Zeman Urban Marek"""),
    },
    "french_cajun": {
        "weight": 1.5,
        "first": _words("""Pierre Jean Luc Marc Andre Francois Guillaume Etienne Remy Antoine Thibault Gaspard Beau Clement Henri Hugo Julien Mathieu Nicolas Olivier Philippe
            Rene Thierry Yves Alcide"""),
        "last": _words("""Boudreaux Thibodeaux Landry Broussard Fontenot Guidry Hebert Arceneaux Comeaux Dupuis Dubois Lefevre Moreau Laurent Simon Michel Leroy Roux
            David Bertrand Morel Girard Andre Mercier Dupont Lambert Bonnet Francois Martinez Legrand Garnier Faure Rousseau Blanc Guerin Muller Henry Roussel
            Nicolas Perrin Morin Mathieu Clement Gauthier Dumont Lopez Fontaine Chevalier Robin Masson Sanchez Gerard Nguyen Boyer Denis Lemaire Duval Joly
            Gautier Roger Roche Roy Noel Meyer Lucas Meunier Jean Perez Marchand Dufour Blanchard Marie Barbier Brun Dumas Brunet Schmitt Leroux Colin
            Fernandez Pierre Renard Arnaud Rolland Caron Aubert Giraud Leclerc Vidal Bourgeois Renaud Lemoine Picard Gaillard Philippe Leclercq Lacroix
            Fabre Dupuy Olivier Rodriguez DaSilva Hubert Louis Charles Guillot Riviere LeGall Guillaume Adam Rey Moulin Gonzalez Berger Lecomte Menard"""),
    },
    "nordic": {
        "weight": 1.5,
        "first": _words("""Erik Lars Nils Anders Magnus Henrik Olaf Sven Bjorn Gunnar Leif Knut Thor Emil Oskar Axel Mikkel Soren Jens Rasmus Viggo Kasper Elias Mattias Johan"""),
        "last": _words("""Andersen Hansen Johansen Olsen Larsen Pedersen Nilsen Kristiansen Jensen Karlsen Johnsen Pettersen Eriksen Berg Haugen Hagen Johannessen Andreassen
            Jacobsen Dahl Jorgensen Halvorsen Henriksen Lund Sorensen Jakobsen Moen Gundersen Iversen Strand Solberg Svendsen Eide Knutsen Martinsen Paulsen
            Bakken Kristoffersen Mathisen Lie Amundsen Nguyen Rasmussen Ali Lunde Solheim Berge Moe Nygard Bakke Kristensen Fredriksen Holm Lien Hauge
            Christensen Andresen Nielsen Knudsen Evensen Saether Aas Myhre Hanssen Ahmed Haugland Thomassen Lindberg Lindgren Eklund Bergstrom Holmberg
            Nystrom Sandberg Forsberg Lindqvist Sundberg Hedlund Axelsson Magnusson Engstrom Sjoberg Hellstrom Wikstrom"""),
    },
    "greek_balkan": {
        "weight": 1.5,
        "first": _words("""Nikos Giorgos Dimitri Kostas Yannis Spiros Christos Panos Stavros Alexandros Petros Manolis Theo Andreas Vasilis Leonidas Dino Demetrius
            Constantine Nick Gus Peter Sam"""),
        "last": _words("""Papadopoulos Vlahos Angelopoulos Nikolaidis Georgiou Petrou Dimitriou Konstantinou Ioannou Papadakis Alexiou Antoniou Karagiannis Stavrou Makris
            Pappas Katsaros Economou Samaras Galanis Vasilakis Kyriakou Mitsakis Zervas Lazaridis Papanikolaou Theodorou Christou Anastasiou Kouros Spanos
            Stathis Pavlakis Manos Zografos Diamantis Leventis Kalogeras Tsakiris"""),
    },
    "african_american": {
        "weight": 33,
        "first": _words("""Marcus Terrell Jamal DeAndre Darnell Tyrone Malik Jalen Isaiah Tyrese Devonte Dontae Antoine Andre Reggie Lamar Curtis Cedric Darius Demetrius
            Deshawn Jerome Maurice Marquis Rashad Terrance Tavon Trevon Xavier Zion Elijah Jaylen Kareem Kendrick Lamont Leroy Lonnie Marlon Montrell Nate
            Obie Quincy Rodney Shawn Tariq Tobias Travis Tre Trey Tyquan Vernon Willie Winston Jabari Jaquan Jarvis Javon Jermaine Jevon Kenyon
            Keshawn Khalil Laquan Mario Micah Mykel Naquan Octavius Pierre Quentin Raheem Roderick Rickey Sheldon Terron Tyree Ulysses Wendell Zeke
            Amari Bryce Cam Chris Damien Dante Darren Davon DeMarco Derrick Devin Donte Dwayne Dwight Earl Emmanuel Gerald Hakeem Isiah Jaden Jamar
            Jaylon Jerod Josiah Julius Kavon Kobe Ladarius Lance Lavar Lorenzo Melvin Nelson Otis Rahsaan Ronnie Sedrick Stanley Terry Tavares Tevin Trayvon
            Tyreek Tyrell Warren Zaire Dashawn Devin Cornelius Clarence Booker Calvin Kelvin Kenny Alvin Brandon Anthony Darryl Gregory Jerry Lawrence"""),
        "last": _words("""Washington Jefferson Jackson Williams Johnson Brown Jones Davis Robinson Harris Thomas Coleman Brooks Booker Banks Gaines Sims Mosley Pickett
            Freeman Hairston Holloway Hopkins Dorsey Merritt McNeil Stallworth Tillman Whitfield Upshaw Burks Crump Calloway Cheeks Dukes Fluker Gadson Gamble
            Gilliam Goode Gresham Hardaway Hargrove Haywood Henley Hightower Hollis Hooks Jeter Kearse Lockett Lofton Mabry Mayfield Moten Nixon Oats Peoples
            Pettway Pinkney Pruitt Rainey Ragland Rembert Rucker Satterfield Scales Seabrook Spivey Staples Sturdivant Swain Tarver Teague Thornton Toliver
            Tolbert Triplett Truitt Tubbs Tyson Vance Veal Waddell Wiggins Wimberly Winfield Witherspoon Womack Wooten Yancey Barnes Bullock Cannon Dozier
            Epps Fleming Greenlee Hammond Harden Hatcher Hawthorne Hendrix Hinton Hoskins Ivory Jeffries Kendrick Leggett Lenoir Lyles Mathis McClain
            McCray McKnight Mebane Mitchum Montgomery Newsome Odom Patton Pernell Pierce Presley Purnell Quarles Rashad Reddick Rhodes Rowland Sanford
            Sharper Shields Simpkins Sneed Stinson Stovall Sutton Talley Thigpen Trammell Tucker Vaughn Walden Waller Weems Whaley Wilder Wofford Worthy
            Yarbrough Younger Abney Adderley Alford Antoine Ballard Bethea Bivens Blackmon Blount Boykin Bradford Bryant Burrell Chatman Clemons Cobbs
            Colvin Crosby Cullors Daye Dobbins Duckett Eason Ellerbe Fennell Foreman Fountain Frierson Gaither Gholston Gilmore Golston Gordon Grimes Hankins"""),
    },
    "hispanic": {
        "weight": 7,
        "first": _words("""Carlos Luis Jose Miguel Javier Diego Mateo Alejandro Fernando Rafael Ricardo Eduardo Sergio Pablo Andres Manuel Francisco Jorge Hector Raul Oscar
            Ruben Gilberto Armando Julio Cesar Emilio Enrique Gustavo Ivan Joaquin Lorenzo Marco Mauricio Nestor Omar Rodrigo Santiago Tomas Victor Adrian
            Alberto Angel Antonio Esteban Felipe Gabriel Guillermo Hugo Isaac Jesus Leonardo Nicolas Rolando Salvador Samuel Xavier Ezequiel Abel Cristian"""),
        "last": _words("""Garcia Rodriguez Martinez Hernandez Lopez Gonzalez Perez Sanchez Ramirez Torres Flores Rivera Gomez Diaz Reyes Cruz Morales Ortiz Gutierrez Chavez
            Ramos Ruiz Alvarez Mendoza Castillo Jimenez Vasquez Moreno Herrera Medina Aguilar Vargas Castro Fernandez Guzman Munoz Mendez Salazar Soto
            Delgado Pena Rios Alvarado Sandoval Contreras Valdez Guerrero Santiago Estrada Ortega Cortez Luna Figueroa Dominguez Acosta Maldonado Navarro
            Vega Campos Fuentes Ibarra Cardenas Mejia Rojas Ochoa Padilla Cervantes Trujillo Villarreal Zamora Serrano Barrera Duran Montoya Escobar
            Bautista Carrillo Lara Solis Valencia Orozco Montes Pacheco Quintero Calderon Cabrera Arroyo Esparza Nunez Velazquez Segura Salinas Tapia
            Zavala Barajas Olivares Villanueva Gallegos Macias Palacios Benitez Cisneros Meza Arellano Avila Lozano Rangel Corona Bravo Robles Soria"""),
    },
    "polynesian": {
        "weight": 4,
        "first": _words("""Sione Tevita Viliami Siaosi Malakai Mosese Tua Junior Isaac Manu Taylor Fa'alele Penei Haloti Vita Lote Ioane Ofa Sefo Fetu Tavita Filipo Ioasa
            Kalani Keanu Kekoa Makoa Nainoa Kainoa Koa Kai Mahina Pita Talanoa Uati Samu Tui Aleki Lemoi Siale Apelu Tali Etu Sama"""),
        "last": _words("""Tagovailoa Tuiasosopo Fa'aeteete Mataele Leiataua Lauvao Taumoepeau Havili Vaitai Toailoa Pulu Talanoa Tuipulotu Fonoti Faleolo Sapolu Vakalahi
            Tupou Fifita Vaipulu Mafi Latu Finau Fakatou Naufahu Kaufusi Pole Tonga Manumaleuna Lealao Seumalo Soliai Alapati Aumua Faumuina Maiava Nuu
            Pouncey Saleapaga Salave'a Tuliaupupu Uluave Poutasi Tafuna Tauiliili Fiaseu Moala Kioa Taufa Ioane Leota Tuitele Ala Kamakana Kahananui Kealoha
            Akana Kanahele Kekuewa Makua Nakoa Pua Naone Kapule Keliihoomalu Kamaka Kauwila"""),
    },
    "west_african": {
        "weight": 3,
        "first": _words("""Chidi Emeka Obinna Ikenna Chukwuemeka Tunde Femi Kwame Kofi Kwesi Yaw Kojo Kwabena Ade Olu Segun Babatunde Chinedu Nnamdi Uche Ifeanyi Osita Ebuka
            Tobechi Chijioke Amadi Seun Dayo Kelechi Obi Jide Nkosi Sekou Mamadou Ousmane Ibrahim Moussa Cheikh Abdoulaye Idris Emmanuel Samuel Daniel"""),
        "last": _words("""Okafor Okonkwo Adeyemi Adeleke Balogun Nwosu Nwankwo Eze Obi Ogunleye Oyelaran Okoye Onyeka Chukwu Anyanwu Igwe Ekwueme Nnadi Abiodun Oladipo
            Afolabi Bamidele Fashola Ogbonna Umeh Uzoma Asante Mensah Boateng Owusu Appiah Osei Agyeman Amoah Antwi Danquah Kuffour Sarpong Acheampong
            Diallo Traore Camara Keita Toure Diop Ndiaye Sow Fall Gueye Sy Cisse Bah Barry Sylla Konate Coulibaly Kone Ouattara Mbeki Dlamini Nkosi Moyo
            Banda Mwangi Otieno Kamau Odhiambo Wanjiru"""),
    },
    "caribbean": {
        "weight": 1.5,
        "first": _words("""Jean Wilner Fabrice Emmanuel Pierre Evens Jovany Kervens Stanley Rodney Ricardo Winston Delroy Devon Garfield Everton Dwight Trevor Marlon Rohan
            Chevaughn Dane Junior Nicholas Omari Shaquille Raheem Kemar"""),
        "last": _words("""Pierre Joseph Jean Louis Baptiste Charles Etienne Francois Saint-Louis Jean-Baptiste Toussaint Desir Celestin Dorval Exantus Fleury Gousse Janvier
            Laguerre Lamour Moise Noel Philippe Previl Simeon Telemaque Thelusma Vil Brown Campbell Clarke Edwards Grant Henry Lewis McKenzie Morgan Reid
            Richards Roberts Samuels Thompson Walker Whyte Williams Bailey Barrett Blackwood Chambers Ellis Gayle Haughton Lawrence Lindo Powell Rowe Spence"""),
    },
    "east_asian": {
        "weight": 1,
        "first": _words("""Kenji Hiroshi Takeshi Daisuke Ryu Kazuki Hideo Jin Min-jun Seo-jun Do-yun Wei Jun Li Ming Chen Hao Tao Jian Bo Kevin Brian Eric Daniel David
            Justin Jason Andrew Steven Ryan Tony"""),
        "last": _words("""Tanaka Suzuki Sato Takahashi Watanabe Ito Yamamoto Nakamura Kobayashi Kato Kim Lee Park Choi Jung Kang Cho Yoon Jang Lim Han Wang Li Zhang Liu
            Chen Yang Huang Zhao Wu Zhou Xu Sun Ma Zhu Hu Guo He Lin Luo Gao Zheng Liang Xie Tang Nguyen Tran Le Pham Hoang Vo Dang Bui Do Ngo Duong Ly"""),
    },
    "south_asian": {
        "weight": 0.5,
        "first": _words("""Arjun Rohan Vikram Rahul Amit Raj Sanjay Anil Ravi Suresh Kiran Dev Nikhil Aryan Karan Sameer Imran Farhan Bilal Hassan Jason Neil Sunny"""),
        "last": _words("""Patel Singh Kumar Sharma Gupta Shah Reddy Rao Iyer Nair Menon Khan Ahmed Ali Hussain Malik Sheikh Chowdhury Rahman Mehta Joshi Desai Kapoor Chopra
            Verma Bhatt Pillai Das Banerjee Mukherjee Agarwal Bose"""),
    },
    "arabic": {
        "weight": 0.8,
        "first": _words("""Omar Yusuf Karim Tariq Khalid Hassan Hussein Ali Ahmad Mustafa Ibrahim Amir Samir Nabil Faisal Rashid Zaid Malik Jamal Idris Bilal Walid Marwan
            Sami Adel Fadi Elias Joseph George"""),
        "last": _words("""Haddad Khoury Nasser Saleh Mansour Hamdan Farah Aziz Qureshi Rahman Said Abboud Sabbagh Nassar Bishara Habib Karam Hakim Jaber Kassab Masri
            Najjar Suleiman Tamimi Yousef Zayed Abdullah Ahmed Hussein Ibrahim Mohammed Salem Shaheen Issa Atallah Boutros Dagher Ghanem Khalil Makhlouf"""),
    },
    "brazilian_portuguese": {
        "weight": 0.8,
        "first": _words("""Thiago Rafael Gabriel Lucas Mateus Felipe Bruno Rodrigo Joao Pedro Diego Caio Vitor Leandro Matheus Gustavo Henrique Fabio Marcelo Ronaldo Paulo
            Nuno Tiago Duarte Goncalo"""),
        "last": _words("""Silva Santos Oliveira Souza Rodrigues Ferreira Alves Pereira Lima Gomes Costa Ribeiro Martins Carvalho Almeida Lopes Soares Fernandes Vieira Barbosa
            Rocha Dias Nascimento Andrade Moreira Nunes Marques Machado Mendes Freitas Cardoso Ramos Goncalves Santana Teixeira Pinto Correia Moura Cavalcanti"""),
    },
}

# probabilité qu'un prénom anglo-américain accompagne un nom de cette origine (mélange courant)
ANGLO_FIRST_SHARE = {"anglo": 1.0, "irish_scots": 0.35, "german_dutch": 0.5, "italian": 0.55, "slavic": 0.4, "french_cajun": 0.4, "nordic": 0.5,
                     "greek_balkan": 0.35, "african_american": 0.30, "hispanic": 0.20, "polynesian": 0.35, "west_african": 0.35, "caribbean": 0.35,
                     "east_asian": 0.45, "south_asian": 0.4, "arabic": 0.25, "brazilian_portuguese": 0.2}

_ORIGINS = list(POOLS)
_WEIGHTS = [POOLS[o]["weight"] for o in _ORIGINS]


def _dedupe(words):
    seen, out = set(), []
    for w in words:
        if w not in seen:
            seen.add(w)
            out.append(w)
    return out


_TAKEN = {"loaded": False, "names": set()}
_NAME_FILES = ["Players/all_players_ratings.csv", "Players/archived_players.csv", "Players/retired_players.csv", "Draft/all_prospects_ratings.csv",
               "Coaches/coaches.csv", "Teams/gms.csv"]


def _load_taken():
    """Noms déjà utilisés dans la partie (joueurs, retraités, prospects, coachs, GM) : un nom n'est jamais donné deux fois."""
    if _TAKEN["loaded"]:
        return _TAKEN["names"]
    _TAKEN["loaded"] = True
    try:
        import pandas as pd
        for path in _NAME_FILES:
            if os.path.exists(path):
                df = pd.read_csv(path)
                for col in ("name", "Name", "coach_name", "gm_name"):
                    if col in df.columns:
                        _TAKEN["names"].update(df[col].dropna().astype(str))
        from Draft import legends
        _TAKEN["names"].update(legends.names())                                    # réservés aux personnages emblématiques
    except Exception:  # noqa: BLE001 - sans fichiers lisibles, on garantit seulement l'unicité au sein du processus
        pass
    return _TAKEN["names"]


def reset_taken():
    _TAKEN.update(loaded=False, names=set())


def pick_name(rng=None):
    """Nom complet « NOM  Prénom » (même format que les anciennes listes : nom en majuscules, deux espaces), jamais déjà utilisé."""
    taken = _load_taken()
    for attempt in range(2200):
        r = rng if (rng is not None and attempt < 200) else random               # au-delà de 200 essais : tirages libres (graine fixe épuisée)
        origin = r.choices(_ORIGINS, _WEIGHTS)[0]
        pool = POOLS[origin]
        first = r.choice(POOLS["anglo"]["first"]) if r.random() < ANGLO_FIRST_SHARE[origin] and origin != "anglo" else r.choice(pool["first"])
        name = r.choice(pool["last"]).upper() + "  " + first
        if name not in taken:
            break
    else:
        name += " Jr"                                                           # espace de noms saturé : improbable
    taken.add(name)
    return name


def flat_lists():
    """(prénoms, noms) en listes plates dont la fréquence reflète les poids des origines (pour les coachs et les GM)."""
    firsts, lasts = [], []
    total = sum(_WEIGHTS)
    for origin in _ORIGINS:
        pool = POOLS[origin]
        share = POOLS[origin]["weight"] / total
        f_words, l_words = _dedupe(pool["first"]), _dedupe(pool["last"])
        f_copies = max(1, round(share * 40000 / len(f_words) * 0.7))
        l_copies = max(1, round(share * 40000 / len(l_words)))
        firsts += f_words * f_copies
        lasts += [w.upper() for w in l_words] * l_copies
        anglo = _dedupe(POOLS["anglo"]["first"])
        firsts += anglo * max(0, round(share * 40000 * ANGLO_FIRST_SHARE[origin] / len(anglo) * 0.3)) if origin != "anglo" else []
    return firsts, lasts


def write_files():
    firsts, lasts = flat_lists()
    random.Random(7).shuffle(firsts)
    random.Random(8).shuffle(lasts)
    with open(os.path.join(_DIR, "firstnames.csv"), "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(firsts) + "\n")
    with open(os.path.join(_DIR, "surnames.csv"), "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(lasts) + "\n")
    return len(firsts), len(lasts)


if __name__ == "__main__":
    print("First name, last name written:", write_files())
