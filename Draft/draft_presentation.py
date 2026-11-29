import pandas
def main():
    df = pandas.read_csv("Players/all_prospect.csv")


    df = df.sort_values("grade", ascending = False)
    tmpdf = df[df['espn_grade'] == "A+"]
    tmpdf =tmpdf.drop(columns = ['Unnamed: 0'])

    if tmpdf.shape[0] != 0:

        string = "Can you make a conversation between journalists about these generational prospects for the nfl draft, without saying the grades explicitly ? Thank you  ! \n"
        for index,row in tmpdf.iterrows():
            s= row.dropna()
            
            for i in range(0,len(s)):
                string = string + s.index[i] + " : " + str(s[i]) +" ,"
            string = string + '\n'

    else:
        tmpdf = df[df['espn_grade'] == "A"]
        if tmpdf.shape[0] != 0:
            string = "Can you make a conversation between journalists about these exceptional prospects for the nfl draft, without saying the grades explicitly ? Thank you  ! \n"
            for index,row in tmpdf.iterrows():
                s= row.dropna()
                
                for i in range(0,len(s)):
                    string = string + s.index[i] + " : " + str(s[i]) +" ,"
                string = string + '\n'
        else:
            tmpdf = df[df['espn_grade'] == "A-"]
            string = "Can you make a conversation between journalists about these blue-chip prospects for the nfl draft, without saying the grades explicitly ? Thank you  ! \n"
            for index,row in tmpdf.iterrows():
                s= row.dropna()
                
                for i in range(0,len(s)):
                    string = string + s.index[i] + " : " + str(s[i]) +" ,"
                string = string + '\n'







    print(string)
    text_file = open("top_prospects", "w")
    
    #write string to file
    text_file.write(string)
    
    #close file
    text_file.close()