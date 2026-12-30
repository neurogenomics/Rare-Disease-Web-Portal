from unittest import TestCase
from scripts.priority_sample import draw


class SampleTests(TestCase):
    def test_group_partition_and_exclusion(self):
        records = [dict(id=str(i),entity=str(i//2),genes=["X"] if i==0 else [],states="?")
                   for i in range(20)]
        a = draw(records,{"X"},3,84)
        self.assertEqual(a,draw(list(reversed(records)),{"X"},3,84))
        self.assertEqual(len(a),3)
        for entity,band,k,total,ids in a:
            self.assertEqual((band,k,total,len(ids)),("no link in group",3,9,2))
            self.assertNotEqual(entity,"0")
        self.assertEqual(len(draw(records,{"X"},50,84)),9)
