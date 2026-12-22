"""
Names for the villagers: real Slavic names from medieval Poland.

Most are made of two old words, such as Bolesław ("more" + "fame") or Dobrogost ("good" +
"guest"). They were in everyday use until saints' names replaced most of them in the
1400s and 1500s. The lists follow Polish Wikipedia's, which also hold some later names made
in the same style.

A name is only a label. No villager can sense it and nothing in the world depends on it, so
the lists can be changed freely.
"""

MEN = """
Barnim Będzimir Biezdziad Blizbor Bodzęta Bogdan Boguchwał Bogumił Bogusław Bolebor Bolelut Bolemir
Bolesław Borzygniew Borzymir Borzysław Borzywoj Bożebor Bożydar Bratumił Bronimir Bronisław Budzigniew
Budzimir Budzisław Budziwoj Chociebor Chociemir Chociesław Chwalibog Chwalimir Chwalisław Ciechosław
Cieszybor Cieszymir Cieszysław Częstobor Częstomir Dalebor Dalemir Dobiegniew Dobiesław Dobrogost
Dobromił Dobromir Dobrosław Domamir Domarad Domasław Drogomir Drogosław Dzierżykraj Dzierżysław
Gniewomir Gniewosław Godzimir Godzisław Gosław Gościrad Gościsław Grodzisław Grzymisław Imisław
Izbygniew Jarogniew Jaromir Jaropełk Jarosław Kazimierz Krzesimir Krzesisław Krzywosąd Lasota Lech
Leszek Lubomir Lubosław Ludomir Lutobor Lutomir Lutosław Małomir Masław Mieszko Miłobor Miłorad
Miłosław Miłosz Mirogniew Mirosław Mszczuj Mścibor Mścisław Mściwoj Myślibor Namysław Nawoj Niedamir
Niemir Niemoj Odolan Pakosław Poniat Przedbor Przedpełk Przedwoj Przemysł Przemysław Przybygniew
Przybysław Racibor Racimir Radociech Radogost Radomił Radomir Radosław Radzim Rościsław Sambor
Sędzimir Sędzisław Sędziwoj Sieciech Siemomysł Siemowit Skarbimir Sławobor Sławomir Sobiebor
Sobiesław Spycimir Stanisław Stojgniew Stronisław Strzeżymir Strzeżysław Sulibor Sulimir Sulisław
Świętobor Świętomir Świętopełk Świętosław Tomisław Trzebiesław Twardosław Tworzymir Uniesław Wacław
Warcisław Wielisław Więcesław Wisław Witosław Władysław Włodzimierz Włodzisław Wojciech Wojsław
Wrocisław Wszebor Wyszesław Zawisza Zbigniew Zbylut Zbysław Zdzisław Żegota Żelisław
Żyrosław
""".split()

WOMEN = """
Bogdana Bogna Boguchwała Bogumiła Bogusława Bolemira Bolesława Borzysława Bożena Bratumiła Bronimira
Bronisława Budzisława Chwalimira Chwalisława Ciechosława Cieszysława Czcibora Częstobrona Dalebora
Damroka Dąbrówka Dobiegniewa Dobiesława Dobrawa Dobrochna Dobrogniewa Dobromiła Dobromira Dobroniega
Dobrosława Dobrosułka Dobrowieść Dobrożyźń Domasława Drogomira Drogosława Godzimira Godzisława Gosława
Gościrada Gościsława Grodzisława Grzymisława Imisława Izbygniewa Jarogniewa Jaromira Jarosława Kazimiera
Krzesisława Lubomiła Lubomira Lubosława Ludmiła Ludomiła Ludomira Lutosława Małomira Miła Miłochna
Miłorada Miłosława Mira Mirogniewa Mironiega Mirosława Mszczuja Mścisława Myślibora Nasława Nawoja
Nawojka Niedomira Niegosława Pakosława Przedsława Przemysława Przybysława Racisława Radochna Radomiła
Radomira Radosława Radzisława Rościsława Rzepicha Sędzisława Sieciesława Skarbimira Sława Sławobora
Sławomira Sobiesława Stanisława Stronisława Strzeżysława Sulisława Szczęsna Świętochna Świętomira
Świętosława Tolisława Tomiła Tomisława Trzebiesława Wacława Wanda Wielisława Wiesława Więcesława
Wirzchosława Wisława Witosława Władysława Włodzisława Wojsława Wrocsława Wszebora Wszemiła Wyszeniega
Wyszesława Zbysława Zdzisława Żelisława Żyrosława Żywia Żywisława
""".split()


def pick(woman, number, used):
    """A name for a newborn. `number` is the luck of the draw and `used` holds everyone's names
    so far. If the drawn name is taken, the next free one in the list is given, so no two people
    share a name. In a very long history the names run out; then they come back with a number,
    like kings: Mieszko, Mieszko II, Mieszko III."""
    names = WOMEN if woman else MEN
    count = 1
    while True:
        for i in range(len(names)):
            name = names[(number + i) % len(names)]
            if count > 1:
                name += " " + roman(count)
            if name not in used:
                return name
        count += 1


def roman(n):
    out = ""
    for value, letters in ((100, "C"), (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while n >= value:
            out, n = out + letters, n - value
    return out
